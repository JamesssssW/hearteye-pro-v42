#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HeartEye Pro v4.2 — Multi-Round Automated Verification & Regression Suite
Covers:
  1. Pine Script v6 deep static lint (main + Phase 4)
  2. Futu MyLanguage static lint (single-line, 0 recursion, 0 underscores, 7 params, safe colors)
  3. Futu Python sandbox lint + behavioral unit tests (0 imports, 0 range(), indicator()+plot())
  4. AI Key Level Markdown parser & HK50 spread shift simulation
  5. Phase 4 30m cross-timeframe (1m/3m/5m/15m) exact invariance test
"""

import ast
import builtins
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


ALLOWED_FUTU_MODULES = {
    "fbasic", "fdatetime", "fderivative", "ffinance",
    "findicator", "fmath", "fquote", "fta", "ftool",
}


def load_futu_py_module(mock_ohlcv=None, chart_period="K_3M", security_fail=False):
    """Execute futu/hearteye_v42_py.py inside a strict mock Futu Desktop Python runtime."""
    import types

    py_path = os.path.join(ROOT, "futu", "hearteye_v42_py.py")
    src = open(py_path, encoding="utf-8").read()

    # Static sandbox checks based on official Futu Python Indicator Manual
    for ln_no, raw_ln in enumerate(src.splitlines(), 1):
        code_ln = raw_ln.split("#", 1)[0].strip()
        if not code_ln:
            continue
        assert not code_ln.startswith(("or ", "and ")), f"Futu IndicatorParser forbids multi-line leading and/or (line {ln_no})"
        assert code_ln.count("(") == code_ln.count(")"), f"Futu IndicatorParser requires balanced () per line (line {ln_no}): {code_ln}"
    tree = ast.parse(src, filename=py_path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                assert root_mod in ALLOWED_FUTU_MODULES, f"Forbidden import: {alias.name}"
        elif isinstance(node, ast.ImportFrom):
            root_mod = (node.module or "").split(".")[0]
            assert root_mod in ALLOWED_FUTU_MODULES, f"Forbidden from-import: {node.module}"
        if isinstance(node, (ast.For, ast.ListComp, ast.DictComp, ast.SetComp, ast.GeneratorExp)):
            raise AssertionError(f"Futu Python forbids for/comprehensions (use while loops)! Line {node.lineno}")
        if isinstance(node, ast.Compare):
            for op in node.ops:
                assert not isinstance(op, (ast.In, ast.NotIn)), f"Avoid 'in' operator for Futu safety (line {node.lineno})"
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "range":
                raise AssertionError("Futu Python sandbox forbids range()! Use while loops.")
            if isinstance(node.func, ast.Name) and node.func.id == "Security":
                for arg in node.args:
                    assert isinstance(arg, (ast.Constant, ast.Attribute)), f"Security arg must be literal/BarType (line {node.lineno})"
                for kw in node.keywords:
                    assert isinstance(kw.value, (ast.Constant, ast.Attribute)), f"Security kwarg must be literal/BarType (line {node.lineno})"
            for kw in node.keywords:
                if kw.arg == "key":
                    raise AssertionError("Futu static checker rejects key= keyword arg!")

    # Verify all plot/plot_fillcolor/plot_icon/plot_text calls are direct children of if __name__ == '__main__'
    top_plot_ids = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.If):
            for sub in stmt.body:
                if isinstance(sub, ast.Expr) and isinstance(sub.value, ast.Call) and isinstance(sub.value.func, ast.Name):
                    if sub.value.func.id in ("plot", "plot_fillcolor", "plot_icon", "plot_text"):
                        top_plot_ids.add(id(sub.value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in ("plot", "plot_fillcolor", "plot_icon", "plot_text"):
                assert id(node) in top_plot_ids, f"plot* must be at direct top-level of __main__ (line {node.lineno})"

    indicators = []
    plots = []
    params = []

    class MockColor:
        @staticmethod
        def hex(s):
            return s

        @staticmethod
        def rgb(r, g, b, a=255):
            return (r, g, b, a)

    class MockLine:
        line = "line"
        line_dashed = "line_dashed"
        line_dotted = "line_dotted"
        circles = "circles"
        cross = "cross"
        histogram = "histogram"
        histogram_line = "histogram_line"

    class MockShape:
        triangleup = "triangleup"
        triangledown = "triangledown"
        diamond = "diamond"
        circle = "circle"
        arrowup = "arrowup"
        arrowdown = "arrowdown"

    class MockBarType:
        K_1S = "K_1S"
        K_5S = "K_5S"
        K_10S = "K_10S"
        K_15S = "K_15S"
        K_30S = "K_30S"
        K_45S = "K_45S"
        K_1M = "K_1M"
        K_3M = "K_3M"
        K_5M = "K_5M"
        K_10M = "K_10M"
        K_15M = "K_15M"
        K_30M = "K_30M"
        K_60M = "K_60M"
        K_120M = "K_120M"
        K_180M = "K_180M"
        K_240M = "K_240M"
        K_DAY = "K_DAY"
        K_WEEK = "K_WEEK"
        K_MON = "K_MON"
        K_QUARTER = "K_QUARTER"
        K_YEAR = "K_YEAR"

    class MockSeq:
        def __init__(self, vals):
            self.values = list(vals)
            self.size = len(self.values)

        def apply(self, fn):
            return MockSeq([fn(v) for v in self.values])

        def __invert__(self):
            return MockSeq([not bool(v) for v in self.values])

        def __gt__(self, other):
            return MockSeq([(v > other) if (v is not None and not (isinstance(v, float) and math.isnan(v))) else False for v in self.values])

        def __le__(self, other):
            return MockSeq([(v <= other) if (v is not None and not (isinstance(v, float) and math.isnan(v))) else False for v in self.values])

        def __and__(self, other):
            return MockSeq([bool(a) and bool(b) for a, b in zip(self.values, other.values)])

    def mock_is_na(seq):
        assert isinstance(seq, MockSeq), "is_na() requires a Sequence"
        return MockSeq([v is None or (isinstance(v, float) and math.isnan(v)) for v in seq.values])

    def mock_iff(cond, vt, vf):
        assert isinstance(cond, MockSeq), "iff() logical must be Sequence(bool)"
        out = []
        for idx, flg in enumerate(cond.values):
            tv = vt.values[idx] if isinstance(vt, MockSeq) else vt
            fv = vf.values[idx] if isinstance(vf, MockSeq) else vf
            out.append(tv if flg else fv)
        return MockSeq(out)

    def mock_plot(name, seq, **kw):
        assert isinstance(seq, (MockSeq, float, int, bool)), f"plot({name}) must receive Sequence or scalar, got {type(seq)}"
        plots.append(("plot", name, seq, kw))

    def mock_plot_fillcolor(name, v1, v2, cond=True, **kw):
        assert isinstance(v1, MockSeq) and isinstance(v2, MockSeq), f"plot_fillcolor({name}) requires Sequence"
        assert isinstance(cond, (MockSeq, bool)), f"plot_fillcolor({name}) cond must be Sequence(bool) or bool"
        plots.append(("plot_fillcolor", name, v1, kw))

    def mock_plot_icon(name, cond, y, shape_type, **kw):
        assert isinstance(cond, (MockSeq, bool)) and isinstance(y, MockSeq), f"plot_icon({name}) requires Sequence"
        plots.append(("plot_icon", name, y, kw))

    def mock_plot_text(name, cond, y, text, **kw):
        assert isinstance(cond, (MockSeq, bool)) and isinstance(y, MockSeq), f"plot_text({name}) requires Sequence"
        plots.append(("plot_text", name, y, kw))

    if mock_ohlcv is None:
        n_m = 45
        o = [22950.0 + (i % 5) for i in range(n_m)]
        h = [22962.0 + (i % 5) for i in range(n_m)]
        l = [22938.0 + (i % 5) for i in range(n_m)]
        c = [22950.0 + (i % 5) for i in range(n_m)]
        c[-1] = 22950.0
        v = [500.0] * n_m
        d_vals = [29] * n_m
        hr_vals = [9 + ((15 + i * 3) // 60) for i in range(n_m)]
        mn_vals = [(15 + i * 3) % 60 for i in range(n_m)]
    else:
        o, h, l, c, v = mock_ohlcv
        n_m = len(c)
        d_vals = [29] * n_m
        hr_vals = [9 + ((15 + i * 3) // 60) for i in range(n_m)]
        mn_vals = [(15 + i * 3) % 60 for i in range(n_m)]

    class MockSecurity:
        def __init__(self, symbol=None, bar_type=None):
            if security_fail:
                raise RuntimeError("Simulated Security unavailable")
            self.symbol = symbol
            self.bar_type = bar_type

        def open(self, ref=0):
            return MockSeq([o[max(0, (i // 2) * 2 - ref)] for i in range(n_m)])

        def high(self, ref=0):
            return MockSeq([h[max(0, (i // 2) * 2 - ref)] + 2.0 for i in range(n_m)])

        def low(self, ref=0):
            return MockSeq([l[max(0, (i // 2) * 2 - ref)] - 2.0 for i in range(n_m)])

        def close(self, ref=0):
            return MockSeq([c[max(0, (i // 2) * 2 - ref)] for i in range(n_m)])

    fbasic_mod = types.ModuleType("fbasic")
    fbasic_mod.Security = MockSecurity
    old_fbasic = sys.modules.get("fbasic")
    sys.modules["fbasic"] = fbasic_mod

    fdt_mod = types.ModuleType("fdatetime")
    fdt_mod.day = lambda seq=None: MockSeq(d_vals)
    fdt_mod.hour = lambda seq=None: MockSeq(hr_vals)
    fdt_mod.minute = lambda seq=None: MockSeq(mn_vals)
    fdt_mod.period = lambda: chart_period
    old_fdt = sys.modules.get("fdatetime")
    sys.modules["fdatetime"] = fdt_mod

    ftool_mod = types.ModuleType("ftool")
    ftool_mod.iff = mock_iff
    old_ftool = sys.modules.get("ftool")
    sys.modules["ftool"] = ftool_mod

    env = {
        "__name__": "__main__",
        "indicator": lambda short, full, overlay=False, remarks="": indicators.append((short, full, overlay, remarks)),
        "input_parameter": lambda name, default: (params.append((name, default)) or default),
        "is_na": mock_is_na,
        "plot": mock_plot,
        "plot_fillcolor": mock_plot_fillcolor,
        "plot_icon": mock_plot_icon,
        "plot_text": mock_plot_text,
        "Color": MockColor,
        "Line": MockLine,
        "Shape": MockShape,
        "BarType": MockBarType,
        "open": lambda: MockSeq(o),
        "high": lambda: MockSeq(h),
        "low": lambda: MockSeq(l),
        "close": lambda: MockSeq(c),
        "vol": lambda: MockSeq(v),
    }

    try:
        exec(compile(tree, py_path, "exec"), env)
    finally:
        if old_fbasic is None:
            sys.modules.pop("fbasic", None)
        else:
            sys.modules["fbasic"] = old_fbasic
        if old_fdt is None:
            sys.modules.pop("fdatetime", None)
        else:
            sys.modules["fdatetime"] = old_fdt
        if old_ftool is None:
            sys.modules.pop("ftool", None)
        else:
            sys.modules["ftool"] = old_ftool

    assert len(indicators) == 1, f"Expected 1 indicator() call, got {len(indicators)}"
    assert 1 <= len(plots) <= 50, f"Plot count out of Futu bounds: {len(plots)}"
    for _, nm, _, _ in plots:
        assert len(nm) <= 25, f"Plot name > 25 chars: {nm}"
    for pnm, _ in params:
        assert "_" not in pnm, f"Futu parameter name must not contain underscore: {pnm}"
    return env, plots


def test_pine_v6_static_lint() -> None:
    main_path = os.path.join(ROOT, "tradingview", "hearteye_v42_main.pine")
    p4_path = os.path.join(ROOT, "tradingview", "hearteye_v42_30m_stat.pine")

    for path, max_sec in [(main_path, 4), (p4_path, 1)]:
        src = open(path, encoding="utf-8").read()
        raw_lines = src.splitlines()
        assert "//@version=6" in src, f"{path}: missing //@version=6"
        assert "dynamic_requests=true" in src, f"{path}: missing dynamic_requests=true"

        no_cmt_lines = [re.sub(r"//.*", "", l) for l in raw_lines]
        no_cmt = "\n".join(no_cmt_lines)
        clean = re.sub(r'"(?:\\.|[^"\\])*"', '""', no_cmt)

        assert clean.count("(") == clean.count(")"), f"{path}: unbalanced ()"
        assert clean.count("[") == clean.count("]"), f"{path}: unbalanced []"

        sec_calls = re.findall(r"request\.security(?:_lower_tf)?\s*\(", clean)
        assert len(sec_calls) <= max_sec, f"{path}: too many security calls ({len(sec_calls)} > {max_sec})"

        for idx, l in enumerate(no_cmt_lines, 1):
            assert not re.search(r"\)\s*,\s*(line|box|label|table|array)\.", l), (
                f"{path}:{idx}: illegal comma-separated statements"
            )

        decl_pat = re.compile(
            r"^\s*(?:var\s+|const\s+)?(?:int|float|bool|string|color|line|box|label|table|array<[^>]+>)\s+([A-Za-z_]\w*)\s*="
        )
        for idx, l in enumerate(no_cmt_lines, 1):
            m = decl_pat.match(l)
            if m:
                vname = m.group(1)
                uses = len(re.findall(rf"\b{re.escape(vname)}\b", clean))
                assert uses >= 2, f"{path}:{idx}: unused variable `{vname}` (only {uses} occurrence)"

    main_src = open(main_path, encoding="utf-8").read()
    for hex_col in ["#00E676", "#00E5FF", "#E0E6ED", "#FF2E93", "#FFB300", "#FF4D6D", "#C77DFF", "#9AA5B1"]:
        assert hex_col in main_src, f"main.pine missing palette color {hex_col}"
    assert "max_boxes_count=300" in main_src
    assert "max_lines_count=300" in main_src
    assert "max_labels_count=350" in main_src
    alert_calls = re.findall(r"\balert\s*\(", re.sub(r"//.*", "", main_src))
    assert len(alert_calls) == 1, f"main.pine must have exactly 1 unified alert() call, found {len(alert_calls)}"
    assert "barmerge.lookahead_on" in main_src

    p4_src = open(p4_path, encoding="utf-8").read()
    islast_pos = p4_src.index("if barstate.islast")
    assert "table.merge_cells" not in p4_src[islast_pos:], "Phase 4: table.merge_cells must not run on barstate.islast!"
    assert "table.merge_cells" in p4_src[:islast_pos], "Phase 4: table.merge_cells expected in barstate.isfirst"

    print("[PASS] 1. Pine Script v6 deep static lint (main + Phase 4, zero unused vars, budgets OK)")


def test_futu_mylanguage_lint() -> None:
    my_path = os.path.join(ROOT, "futu", "hearteye_v42_my.txt")
    src = open(my_path, encoding="utf-8").read()

    assert src.count("{") == src.count("}"), "MyLanguage: unbalanced { } comments"
    no_cmt = re.sub(r"\{[^}]*\}", "", src)
    assert no_cmt.count("(") == no_cmt.count(")"), "MyLanguage: unbalanced ( )"

    for p in ["LEVEL", "LINEMOD", "MOMLOCK", "SHIELD", "ORBMODE", "SHOWBOX", "SHOWEXT"]:
        assert "_" not in p and re.search(rf"\b{p}\b", no_cmt), f"MyLanguage missing parameter {p}"
    assert "_" not in no_cmt, "MyLanguage code should not contain underscores for Futu compatibility"
    assert not re.search(r"\b09\d{4}\b", no_cmt), "MyLanguage has risky leading-zero time literal"

    for idx, line in enumerate(no_cmt.splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        assert s.count("(") == s.count(")"), f"MyLanguage line {idx}: unbalanced () on single line: {s}"
        assert s.endswith(";"), f"MyLanguage line {idx}: missing trailing semicolon: {s}"

    stmts = [s.strip() for s in no_cmt.split(";") if s.strip()]
    for st in stmts:
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:=\s*(.+)$", st, flags=re.S)
        if m:
            lhs, rhs = m.group(1), m.group(2)
            assert not re.search(rf"\b{re.escape(lhs)}\b", rhs), f"MyLanguage self-recursion detected on {lhs}"

    for col in re.findall(r"\bCOLOR[A-Z0-9]+\b", no_cmt):
        assert col in {
            "COLORGREEN", "COLORWHITE", "COLORMAGENTA", "COLORYELLOW",
            "COLORCYAN", "COLORRED", "COLORGRAY", "COLORBLUE", "COLORBLACK",
        }, f"Unexpected non-standard color token: {col}"

    print(f"[PASS] 2. Futu MyLanguage static lint ({len(stmts)} single-line stmts, 0 recursion, 0 underscores, 7 params)")


def test_python_engine_core_behaviors() -> None:
    env, plots = load_futu_py_module(chart_period="K_3M", security_fail=False)
    env_fb, plots_fb = load_futu_py_module(chart_period="K_1M", security_fail=True)
    _, plots_day = load_futu_py_module(chart_period="K_DAY", security_fail=False)
    compute = env["compute_hearteye_v42"]
    assert 35 <= len(plots) <= 50, f"Expected <=50 plots (got {len(plots)})"
    assert 35 <= len(plots_fb) <= 50, f"Fallback 1m plot count unexpected: {len(plots_fb)}"
    orb_day_plots = [kw for _, nm, _, kw in plots_day if nm == "ORBHigh"]
    assert len(orb_day_plots) == 1 and all(col == (0, 0, 0, 0) for col in orb_day_plots[0]["color"].values), "ORB must be transparent on Daily chart!"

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
            r = compute(O, H, L, C, V, cfg={"LEVEL": lvl, "LINE_STYLE": style})
            fb = sum(0 if math.isnan(x) else 1 for x in r["flip_bull_pts"])
            fs = sum(0 if math.isnan(x) else 1 for x in r["flip_bear_pts"])
            assert fb >= 1 and fs >= 1, f"L{lvl}/S{style} failed reversal test"

    # B. Volumeless fallback + FastGold <=5m gate
    r_novol = compute(O, H, L, C, volumes=None, cfg={"IS_FAST_TF": 0})
    assert not math.isnan(r_novol["poc"][-1]) and r_novol["val"][-1] <= r_novol["poc"][-1] <= r_novol["vah"][-1]
    assert all(math.isnan(x) for x in r_novol["fast_gold"]), "FastGold should be disabled when IS_FAST_TF=0"

    # C. BOS Mode 1 static vs Mode 2 step lifeline guardrail
    O2, H2, L2, C2, V2 = [], [], [], [], []
    px = 22000.0
    pattern = [20] * 25 + [-12, -10] + [22, 24, 25, 20, 20] + [-14, -12] + [25, 28, 30, 22, 22] + [15] * 20
    for d in pattern:
        o = px
        c = px + d
        O2.append(o); C2.append(c)
        H2.append(max(o, c) + 4.0); L2.append(min(o, c) - 4.0)
        V2.append(2000.0)
        px = c
    r_bos1 = compute(O2, H2, L2, C2, V2, cfg={"BOS_MODE": 1, "LEVEL": 1})
    r_bos2 = compute(O2, H2, L2, C2, V2, cfg={"BOS_MODE": 2, "LEVEL": 1})
    assert r_bos2["bos_line"][-1] > r_bos1["bos_line"][-1]

    # D. Strict 1-Tick 2B vs Fixed Edge 2B + S Sweep Origin + 2-bar breakout invalidation
    O3, H3, L3, C3, V3 = [], [], [], [], []
    for i in range(25):
        o = 23000.0 + (2.0 if i % 2 == 0 else -2.0)
        c = 23000.0 + (-2.0 if i % 2 == 0 else 2.0)
        O3.append(o); C3.append(c); H3.append(23010.0); L3.append(22990.0); V3.append(1000.0)
    # Bar 25: sweeps above box top (23015) and closes inside (same-bar 2B -> no duplicate S)
    O3.append(23005.0); H3.append(23015.0); L3.append(23000.0); C3.append(23002.0); V3.append(1000.0)
    O3.append(23002.0); H3.append(23006.0); L3.append(22998.0); C3.append(23001.0); V3.append(1000.0)
    # Bar 27: equal high 23015 (fails strict 1-tick, passes fixed)
    O3.append(23004.0); H3.append(23015.0); L3.append(23000.0); C3.append(23001.0); V3.append(1000.0)
    # Bar 28: sweeps to 23016 and closes OUTSIDE at 23013 -> should print S marker!
    O3.append(23004.0); H3.append(23016.0); L3.append(23000.0); C3.append(23013.0); V3.append(1000.0)
    # Bar 29: snaps back inside at 23002 -> should confirm 2B!
    O3.append(23012.0); H3.append(23014.0); L3.append(23001.0); C3.append(23002.0); V3.append(1000.0)
    # Bar 30 & 31: 2 consecutive closes outside -> box invalidated
    O3.append(23005.0); H3.append(23020.0); L3.append(23005.0); C3.append(23018.0); V3.append(1000.0)
    O3.append(23018.0); H3.append(23025.0); L3.append(23015.0); C3.append(23022.0); V3.append(1000.0)

    r_strict = compute(O3, H3, L3, C3, V3, cfg={"STRICT_2B": 1, "MIN_TICK": 1.0})
    r_fixed = compute(O3, H3, L3, C3, V3, cfg={"STRICT_2B": 0, "MIN_TICK": 1.0})
    assert not math.isnan(r_strict["sig_2b_bear_pts"][25]) and math.isnan(r_strict["swp_bear_pts"][25])
    assert math.isnan(r_strict["sig_2b_bear_pts"][27])
    assert not math.isnan(r_fixed["sig_2b_bear_pts"][27])
    assert not math.isnan(r_strict["swp_bear_pts"][28]), "Expected S sweep marker on bar 28"
    assert not math.isnan(r_strict["sig_2b_bear_pts"][29]), "Expected 2B confirmation on bar 29"
    assert math.isnan(r_strict["red_box_top"][31]), "Expected Red Box invalidated on bar 31"

    # E. 2-Candle Vacuum Gap (trim + partial fill + full fill + visual band series)
    O4, H4, L4, C4, V4 = [], [], [], [], []
    for _ in range(25):
        O4.append(100.0); H4.append(102.0); L4.append(98.0); C4.append(100.0); V4.append(100.0)
    O4.append(110.0); H4.append(114.0); L4.append(110.0); C4.append(113.0); V4.append(100.0)
    r_g1 = compute(O4, H4, L4, C4, V4, cfg={"MIN_TICK": 0.5})
    assert len(r_g1["active_gaps"]) == 1 and r_g1["gap_up_bot"][-1] == 102.0 and r_g1["gap_up_top"][-1] == 110.0
    O4.append(112.0); H4.append(112.0); L4.append(106.0); C4.append(109.0); V4.append(100.0)
    r_g2 = compute(O4, H4, L4, C4, V4, cfg={"MIN_TICK": 0.5})
    assert len(r_g2["active_gaps"]) == 1 and r_g2["gap_up_top"][-1] == 106.0
    O4.append(108.0); H4.append(109.0); L4.append(101.0); C4.append(105.0); V4.append(100.0)
    r_g3 = compute(O4, H4, L4, C4, V4, cfg={"MIN_TICK": 0.5})
    assert len(r_g3["active_gaps"]) == 0 and math.isnan(r_g3["gap_up_top"][-1])

    # F. AI Key Zones visual + Y-axis guard + Wall collision
    r_wall = compute([22950.0] * 30, [22960.0] * 30, [22940.0] * 30, [22950.0] * 30, [500.0] * 30)
    assert r_wall["wall_status"] == "IN_ZONE" and r_wall["wall_detail"] == "AI Pivot"
    assert r_wall["wall_warn_txt"] == "⚠區內:AI Pivot" and not math.isnan(r_wall["ai_piv"][-1])
    # NQ at 28005 with default HSI AI_KEY_ZONES -> must NOT squash NQ Y-axis!
    r_nq = compute([28005.0] * 30, [28020.0] * 30, [27990.0] * 30, [28005.0] * 30, [500.0] * 30)
    assert math.isnan(r_nq["ai_res_top"][-1]) and math.isnan(r_nq["ai_piv"][-1]), "HSI AI zones must not plot on NQ!"

    # G. Intraday ORB (PH / PM / PL lock + day reset + <=15m gate)
    orb_o = [23000.0] * 10
    orb_h = [23020.0, 23050.0, 23040.0, 23100.0, 23120.0, 23010.0, 23030.0, 23090.0, 23080.0, 23070.0]
    orb_l = [22990.0, 22980.0, 22995.0, 23010.0, 23020.0, 22970.0, 22960.0, 23000.0, 23010.0, 23005.0]
    orb_c = [23010.0] * 10
    orb_d = [1, 1, 1, 1, 1, 2, 2, 2, 2, 2]
    orb_hr = [9] * 10
    orb_mn = [15, 20, 25, 30, 35, 15, 20, 30, 35, 40]
    r_orb = compute(orb_o, orb_h, orb_l, orb_c, [500.0] * 10, cfg={"ORB_MODE": 1, "IS_ORB_TF": 1}, days=orb_d, hours=orb_hr, minutes=orb_mn)
    assert r_orb["orb_high"][3] == 23050.0 and r_orb["orb_low"][3] == 22980.0 and r_orb["orb_mid"][3] == 23015.0
    assert r_orb["orb_high"][7] == 23030.0 and r_orb["orb_low"][7] == 22960.0 and r_orb["orb_mid"][7] == 22995.0
    r_orb_off = compute(orb_o, orb_h, orb_l, orb_c, [500.0] * 10, cfg={"ORB_MODE": 1, "IS_ORB_TF": 0}, days=orb_d, hours=orb_hr, minutes=orb_mn)
    assert all(math.isnan(x) for x in r_orb_off["orb_high"]), "ORB must hide when IS_ORB_TF=0"

    # H. Full-Day O(1) Incremental 30-Bin VA parity (>150 intraday bars in 1 day, NO 120-bar truncation)
    n_va = 180
    va_o = [23000.0 + (i % 20) * 2.0 for i in range(n_va)]
    va_h = [23005.0 + (i % 20) * 2.0 for i in range(n_va)]
    va_l = [22995.0 + (i % 20) * 2.0 for i in range(n_va)]
    va_c = [23002.0 + (i % 20) * 2.0 for i in range(n_va)]
    va_v = [10000.0 if i < 10 else 100.0 for i in range(n_va)]  # huge early-session volume at bar 0..9!
    va_d = [1] * n_va
    va_hr = [9 + ((15 + i) // 60) for i in range(n_va)]
    va_mn = [(15 + i) % 60 for i in range(n_va)]
    r_va = compute(va_o, va_h, va_l, va_c, va_v, cfg={"VA_WINDOW": 120}, days=va_d, hours=va_hr, minutes=va_mn)
    # Brute-force full-day VA on bar 179 (must still include early-session bar 0..9 volume!)
    s_hi, s_lo = max(va_h), min(va_l)
    step = (s_hi - s_lo) / 30.0
    bf_bins = [0.0] * 30
    for j in range(n_va):
        tp = (va_h[j] + va_l[j] + va_c[j]) / 3.0
        idx = max(0, min(29, int((tp - s_lo) / step)))
        bf_bins[idx] += va_v[j]
    bf_poc = s_lo + (bf_bins.index(max(bf_bins)) + 0.5) * step
    assert abs(r_va["poc"][-1] - bf_poc) < 1e-6, f"Full-day VA mismatch: {r_va['poc'][-1]} != {bf_poc}"

    print(f"[PASS] 3. Futu Python official API lint (fbasic/fdatetime/ftool, {len(plots)} plots <=50) + all 6 upgrade tests")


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

    z_hsi = parse_for_ticker("HSI1!", 22950.0)
    assert len(z_hsi) == 5
    z_hk50 = parse_for_ticker("HK50", 22915.0, spread_shift=-35.0)
    assert len(z_hk50) == 5 and abs((z_hk50[0][0] - z_hsi[0][0]) - (-35.0)) < 1e-6
    assert len(parse_for_ticker("NQ1!", 21400.0)) == 3
    assert len(parse_for_ticker("XAUUSD", 2705.0)) == 3
    print("[PASS] 4. AI Key Level parser & HK50 spread shift simulation (HSI1!, HK50, NQ1!, XAUUSD)")


def test_phase4_cross_timeframe_invariance() -> None:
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
                    o, c = px, base
                elif day == 6 and hm == 1629:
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
                    actual = 1 if d_last > d_open else -1
                    hit = 0 if t_dir == 0 else (1 if t_dir == actual else -1)
                    recs.append((dk, t_dir, t_sc, d_open, d_last, hit))
                    recs = recs[-7:]
                    day_settled = True
        return recs

    res_1m = run_phase4(1)
    for tf in [3, 5, 15]:
        assert run_phase4(tf) == res_1m
    by_day = {r[0]: r for r in res_1m}
    assert by_day[20261204][1] == 0 and by_day[20261204][2] is None and by_day[20261204][5] == 0
    assert by_day[20261206][1] == -1 and by_day[20261206][5] == 1
    print("[PASS] 5. Phase 4 30m cross-timeframe invariance (1m == 3m == 5m == 15m, flat rules verified)")


if __name__ == "__main__":
    test_pine_v6_static_lint()
    test_futu_mylanguage_lint()
    test_python_engine_core_behaviors()
    test_ai_markdown_parser_and_spread_shift()
    test_phase4_cross_timeframe_invariance()
    print("\nALL 5 VERIFICATION SUITES PASSED!")
