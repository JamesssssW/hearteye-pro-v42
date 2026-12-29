# HeartEye Pro v4.2 — 多平台零重繪技術指標系統

開源、自用、**100% 零重繪（Non-Repainting）** 多平台技術指標系統，涵蓋 **TradingView (Pine Script v6)** 主系統與 Phase 4 外掛，以及 **富途牛牛（麥語言 / Python 指標）** 雙版本移植。

## 目錄結構

```text
hearteye-pro-v42/
├── docs/
│   └── hearteye_v42_spec.md          # 完整技術開發規格書
├── tradingview/
│   ├── hearteye_v42_main.pine        # 主系統 (Phase 1–3：核心線、BOS、ORB、VA、Gap、雙箱2B、AI貼表、HUD、Alert 2.0)
│   └── hearteye_v42_30m_stat.pine    # 獨立外掛 (Phase 4：開市首 30 分鐘動能統計與近 7 日結算面板)
├── futu/
│   ├── hearteye_v42_my.txt           # 富途牛牛「麥語言」主圖版 (電腦 + 手機全平台同步)
│   └── hearteye_v42_py.py            # 富途牛牛「Python 指標」電腦端完全體版
└── tests/
    └── sample_ai_keylevels.md        # AI Key Level 測試用 Markdown 表格範本
```

## 快速上手

### 1. TradingView (Pine Script v6)
- 免費版雙槽友善：主腳本 + Phase 4 外掛只佔 **2 個指標位**。
- 將 `tradingview/hearteye_v42_main.pine` 與 `tradingview/hearteye_v42_30m_stat.pine` 貼入 TradingView Pine Editor 並點擊「Add to chart」。
- 測試 AI Key Level 貼表與 HK50–HSI1! 點差平移時，直接複製 `tests/sample_ai_keylevels.md` 內容貼入主腳本的 `貼入 Markdown Key Level 表格` 欄位。
- 建立警報時選擇 **「Any alert() function call」** 即可統一接收合併後的 Alert 2.0 通知。

### 2. 富途牛牛
- **麥語言主圖版（電腦 + 手機）**：建立主圖指標，貼入 `futu/hearteye_v42_my.txt`，並於參數面板新增 7 項參數（全英數無底線）：`LEVEL`, `LINEMOD`, `MOMLOCK`, `SHIELD`, `ORBMODE`, `SHOWBOX`, `SHOWEXT`。
- **Python 指標版（電腦端完全體）**：貼入 `futu/hearteye_v42_py.py`，按本地桌面端 API 對應行情序列與 `plot()` 介面；亦可在本地執行 `python3 futu/hearteye_v42_py.py` 進行回歸自檢。

## 驗收 Checklist
詳見 [docs/hearteye_v42_spec.md](docs/hearteye_v42_spec.md) 第 5 節。
