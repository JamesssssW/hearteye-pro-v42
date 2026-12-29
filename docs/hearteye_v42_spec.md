# HeartEye Pro v4.2 技術指標系統開發規格書

> **文件用途：** 本規格書用於將「愛美神全地圖 心心眼 v4.2」核心邏輯重寫為自用、開源、零重繪嘅多平台技術指標系統，涵蓋 **TradingView (Pine Script v6)** 主系統與外掛，以及 **富途牛牛 (麥語言 / Python)** 移植版本。

## 1. 專案總覽與建議目錄結構

建議喺工作區建立以下目錄結構，方便分階段開發與版本控管：

```
hearteye-pro-v42/
├── docs/
│   └── hearteye_v42_spec.md          # 本開發規格書
├── tradingview/
│   ├── hearteye_v42_main.pine        # 主系統 (Phase 1–3：核心線、BOS、ORB、VA、Gap、雙箱2B、AI貼表、HUD、Alert 2.0)
│   └── hearteye_v42_30m_stat.pine    # 獨立外掛 (Phase 4：開市首 30 分鐘動能統計與近 7 日結算面板)
├── futu/
│   ├── hearteye_v42_my.txt           # 富途牛牛「麥語言」主圖版 (電腦 + 手機全平台同步)
│   └── hearteye_v42_py.py            # 富途牛牛「Python 指標」電腦端完全體版
└── tests/
    └── sample_ai_keylevels.md        # AI Key Level 測試用 Markdown 表格範本

```

### 核心設計原則

1. **100% 零重繪（Non-Repainting）：** 所有正式轉向標籤、心心、2B 確認、BOS 推進、1m 裂口更新與警報，必須鎖定於 `barstate.isconfirmed`；所有跨時框取數（HTF 方向與紫箱）一律只讀取上一支已完全收線之高時框 K 線（`expr[1]` + `lookahead_on`）。

2. **低效能負擔（防 Heavy Script）：** 主腳本嚴控最多 **4 次** `request.security*` 調用；Markdown 表格解析鎖定喺 `barstate.isfirst` 執行一次；HUD 表格與 AI 區域繪製鎖定喺 `barstate.islast` 渲染。

3. **高對比深色配色：** 預設採用深色友善高對比色系（多頭翠綠 `#00E676` / 亮青 `#00E5FF`、空頭亮白銀 `#E0E6ED` / 霓虹玫紅 `#FF2E93`、極短金線與 PH 琥珀金 `#FFB300`、紅箱 `#FF4D6D`、紫箱 `#C77DFF`、BOS 淺灰 `#9AA5B1`），避免深色底使用難辨認之深藍色。

4. **免費版雙槽友善：** 主系統內置日內價值區間（VAH / POC / VAL），連同獨立 Phase 4 外掛剛好只佔 **2 個指標位**，兼容 TradingView Basic 免費方案。

## 2. 系統分層架構（TradingView Pine Script v6）

```
[Layer 0: 環境與時框閘門]
  └─ 日線或以上自動停用 / 自動識別港期 (HSI, MHI, HK50...) 與美盤品種 / 時區設定 (HKT / 交易所)
        │
        ▼
[Layer 1: 跨時框與跨品種數據層 (最多 4 次 security 調用)]
  ├─ Sec #1: 上位方向 (1m/3m->5m, 5m->15m, 15m->1h) ──► [htfDir, htfAdx]
  ├─ Sec #2: 上一級紫箱 (1m->3m, 3m->5m, 5m->15m, 15m->1h 或固定) ──► [pId, pSt, pTop, pBot, pBrk, p2B...]
  ├─ Sec #3: 1m 下位基準層 (僅 2m–1H 啟用；1m 圖直讀本圖) ──► 供給「今日 1m 裂口雷達」
  └─ Sec #4: 跨品種點差層 (僅 HK50/港指 CFD 且貼表時啟用) ──► 抓 HKEX:HSI1! [time, close] 計 9 棒中位數點差
        │
        ▼
[Layer 2: 核心趨勢與風控引擎 (Group 1 & 2A)]
  ├─ 主結構線 (L1–L4 參數矩陣 + 主力動能同步鎖 + 3 種線型)
  ├─ 長浪坐浪護盾 (HTF 狀態機攔截 + 護盾微標記 + 2.2x 破盾解鎖)
  ├─ 極短坐浪金線 (僅 <=5m 生效) + 順勢延續心心 (5 重共振)
  └─ 結構破壞線 BOS (模式 1 靜態起點 / 模式 2 階梯生命線 1.8x 護欄)
        │
        ▼
[Layer 3: 空間結構與價格行為引擎 (Group 2B, 3 & 6)]
  ├─ 開市水平 ORB (港期 09:15–09:29 HKT / 美盤 09:30–09:44 NY) + 內置日內 VAH / POC / VAL
  ├─ 兩燭真空裂口 (Gap) 色帶 (向前修剪 20 棒影線 + 部分回補收窄) + 今日 1m 未補裂口雷達
  ├─ 紅紫雙層橫行箱 + 正式 2B 掃邊收回 FSM (嚴格遞進 1 Tick / 固定箱沿 / 雙箱合併 / S 起掃標記)
  └─ AI Key Level Markdown 貼表解析 + ±20% 遠價過濾 + HSI1! 點差自動平移
        │
        ▼
[Layer 4: 聯動診斷、HUD 與 Alert 2.0 (Group 4 & 5)]
  ├─ 空間撞牆診斷 (身處 / 貼近 AI 區域)
  ├─ 右上角主 HUD (中號清晰 / 極簡單行 / 隱藏)
  └─ 統一 Alert 2.0 (單一 Any alert() function call 合併同棒事件 + 附撞牆預警)

```

### 物件配額預算（Pine Script v6）

* `max_boxes_count = 300`（紅箱 $\le 10$、紫箱 $1$、Gap $\le 10$、AI 區帶 $\le 30$）

* `max_lines_count = 300`（PH/PL/中軸、VAH/POC/VAL、BOS、2B `S` 比較線、AI 單價線）

* `max_labels_count = 350`（全部使用 FIFO 陣列池定額回收）

## 3. 核心數學公式與演算法規格

### 3.1 核心結構線（Supertrend-ATR 單向棘輪）與 L1–L4 參數矩陣

$$
\text{TR}_t = \max\big(H_t - L_t,\; \vert{}H_t - C_{t-1}\vert{},\; \vert{}L_t - C_{t-1}\vert{}\big), \qquad \text{ATR}_n(t) = \text{RMA}(\text{TR}_t, n)
$$

$$
B_t = \text{EMA}\!\left(\frac{H_t + L_t}{2},\; p_{\text{base}}\right), \qquad U^{\text{raw}}_t = B_t + m \cdot \text{ATR}_n(t), \qquad L^{\text{raw}}_t = B_t - m \cdot \text{ATR}_n(t)
$$

$$
L^{\text{trail}}_t = \begin{cases} \max(L^{\text{raw}}_t,\; L^{\text{trail}}_{t-1}) & \text{if } C_{t-1} > L^{\text{trail}}_{t-1} \\ L^{\text{raw}}_t & \text{otherwise} \end{cases}, \qquad U^{\text{trail}}_t = \begin{cases} \min(U^{\text{raw}}_t,\; U^{\text{trail}}_{t-1}) & \text{if } C_{t-1} < U^{\text{trail}}_{t-1} \\ U^{\text{raw}}_t & \text{otherwise} \end{cases}
$$

* **翻多候選：** $C_t > U^{\text{trail}}_t + \delta \cdot \text{ATR}_n(t)$

* **翻空候選：** $C_t < L^{\text{trail}}_t - \delta \cdot \text{ATR}_n(t)$

| 過濾檔位 | ATR 週期 $n$ | 基準 EMA $p_{\text{base}}$ | ATR 倍數 $m$ | 突破緩衝 $\delta$ | 動能鎖量比 $\theta_{\text{vol}}$ | 心心冷卻 $K_{\text{cool}}$ | 
| ----- | ----- | ----- | ----- | ----- | ----- | ----- | 
| 1\. 全景模式 (L1) | 10 | 3 | 1.6 | 0.00 | 0.80 | 5 | 
| 2\. 平衡模式 (L2) | 12 | 4 | 2.2 | 0.05 | 0.90 | 6 | 
| 3\. 實戰精選 (L3) | 14 | 5 | 2.8 | 0.10 | 1.00 | 8 | 
| 4\. 極致狙擊 (L4, 預設) | 14 | 6 | 3.4 | 0.15 | 1.10 | 10 | 

* **三種結構線型態（翻轉首棒強制重置為** $S^{\text{step}}_t$ **防斜線拖尾）：**

  * 階梯鎖定線：$S^{\text{step}}_t$

  * 動態軌跡線：$S^{\text{dyn}}_t = 0.50 \cdot S^{\text{step}}_t + 0.50 \cdot S^{\text{dyn}}_{t-1}$

  * 絲滑流光線：$S^{\text{silk}}_t = 0.25 \cdot S^{\text{step}}_t + 0.75 \cdot S^{\text{silk}}_{t-1}$

### 3.2 主力動能同步鎖（Momentum Lock）

1. **燭體力度：** $\frac{\vert{}C_t - O_t\vert{}}{\max(H_t - L_t, \epsilon)} \ge 0.35 \;\land\; \frac{\vert{}C_t - O_t\vert{}}{\text{ATR}_{14}(t)} \ge 0.25$（翻多須收陽、翻空須收陰）。

2. **動能偏向：** 翻多要求 $\text{EMA}_9 > \text{EMA}_{21}$ 或 $\text{RSI}_{14} > 52$；翻空要求 $\text{EMA}_9 < \text{EMA}_{21}$ 或 $\text{RSI}_{14} < 48$。

3. **量能／趨勢鎖：** 有量品種要求 $\frac{V_t}{\text{SMA}(V,20)} \ge \theta_{\text{vol}}$ 或 $\text{ADX}_{14} \ge 18$；無量品種自動降級為純檢查 $\text{ADX}_{14} \ge 18$。

4. **暴力突破逃生閥：** 收線打穿結構線 $\ge 1.5 \cdot \text{ATR}_{14}$ 時強制豁免動能鎖。

### 3.3 長浪坐浪護盾（HTF Shield）

* 護盾開啟且細圖產出逆上位方向（$D^{\text{cand}}_t = -D^{\text{HTF}}_t$）候選翻轉時，若偏離追蹤線 $< 2.2 \cdot \text{ATR}_{14}$，則維持原方向並記錄攔截微標記（上方盾=攔截空頭、下方盾=攔截多頭）。

* 若偏離 $\ge 2.2 \cdot \text{ATR}_{14}$ 或大圖已轉向，立即解鎖放行。

### 3.4 極短坐浪金線與順勢延續心心（♥）

* **極短坐浪金線（**$\le 5\text{m}$**）：** 獨立快速 ATR 單向棘輪，$n_{\text{fast}} = 7$、$m_{\text{fast}} = 1.35$、基準價 $\frac{H_t + L_t}{2}$。

* **順勢心心（多頭為例，空頭對稱）：**

  1. 同向結構維持 $\ge 5$ 棒且 $D_t = D^{\text{HTF}}_t = +1$。

  2. 近 3 棒最低價 $\le S_t + 0.35 \cdot \text{ATR}_{14}$。

  3. 收陽且 $C_t > S_t$，並滿足 $C_t > H_{t-1}$ 或下影線 $\ge 1.2 \cdot \vert{}C_t - O_t\vert{}$。

  4. $\text{RSI}_7(t) > \text{RSI}_7(t-1) \;\land\; \text{RSI}_7(t-1) < 55 \;\land\; (C_t - S_t \le 1.4 \cdot \text{ATR}_{14})$。

  5. 距上顆心心 $\ge K_{\text{cool}}$ 棒。

### 3.5 結構破壞線 BOS（模式 1 & 模式 2）

* **模式 1（靜態起點）：** 翻轉首棒鎖定近 8 棒極值（多頭 $\min_{i=0}^{7} L_{t-i}$、空頭 $\max_{i=0}^{7} H_{t-i}$），同向內保持水平。

* **模式 2（階梯生命線，多頭為例）：** 出現 1–2 支以上反色陰燭回踩時記錄回踩低點 $L_{\text{pb}}$ 與回踩前浪高 $H_{\text{trigger}}$；待後續收線正式突破 $C_t > H_{\text{trigger}}$（Micro-BOS）時，計算：
  

  $$
  B_{\text{cand}} = \min\!\Big(L_{\text{pb}},\; C_t - 1.8 \cdot \text{ATR}_{14}(t)\Big)
  $$

  
  若 $B_{\text{cand}} > B_{\text{BOS}}$，則將參考位單調上移至 $B_{\text{cand}}$。

### 3.6 空間結構模組（ORB、Gap、雙層箱、2B、AI 貼表）

* **ORB 開市水平（**$\le 15\text{m}$**）：** 港期鎖定 HKT `09:15–09:29`、美盤鎖定 NY `09:30–09:44` 之 `PH`、`PL` 及 `(PH+PL)/2` 中軸。

* **內置日內價值區間（VAH/POC/VAL）：** 30 Bins Session Volume/TPO Profile（70% Value Area），無量品種自動以權重 `1.0` 降級為 TPO。

* **兩燭真空裂口（Gap）：** 比較相鄰兩棒完整影線（`low > high[1]` 或 `high < low[1]`），向前修剪 20 棒重疊影線，部分回補自動收窄、全補移除。1m 裂口雷達於港期僅在日市（`09:15–12:00`、`13:00–16:30`）新增，夜期只補唔加，每日 `09:15` 清空。

* **紅紫雙層箱與正式 2B FSM：**

  * 箱型形成條件（平衡模式）：連續 7 棒區間高度 $\le 2.0 \cdot \text{ATR}_{14}$、$\text{ADX}_{14} < 28$、最大單棒實體 $\le 0.68 \times \text{區間高度}$。

  * 正式 2B 比較價：`1. 嚴格遞進極值` 要求同箱同邊再掃須越過前次掃邊極值至少 `1 Tick`；`2. 固定箱沿` 比較原箱頂／底。於起掃當棒或其後 `2/3/4` 棒內收市縮回箱內即確認；紅紫同棒同邊確認合併為「雙箱 2B」。

* **AI Key Level 貼表與點差平移：** 解析 Markdown 表格（支援 `**粗體**`、全形符號、`[SYMBOL]` 多市場分段），自動過濾現價 $\pm 20\%$ 以外遠價區；切換至 `HK50/HK33/HS50/HKG50` 時，取與 `HKEX:HSI1!` 收線時間戳完全一致之最近最多 9 棒差價中位數自動平移。

### 3.7 Phase 4：開市首 30 分鐘動能統計外掛

* 適用時框：`1m / 3m / 5m / 15m` 標準 K 線，統一以底層 `1m` 數據驅動（確保切時框結果一致）。

* 適用時段：

  * `HSI1!`：HKT `09:15` 開市 $\to$ `09:45` 鎖定 $\to$ `16:30` 結算（剔除 `12:00–13:00` 午休）

  * `NQ1! / ES1!`：NY ETH `09:30` 開市 $\to$ `10:00` 鎖定 $\to$ `16:00` 結算

  * `GC1!`：NY ETH `08:30` 開市 $\to$ `09:00` 鎖定 $\to$ `13:30` 結算

  * 自用解鎖模式：支援 `MHI / HK50 / MNQ / QQQ / SPY / XAUUSD` 等任意品種。

* **0–100 分信心評分：** 淨位移比（40 分）＋ 收盤位置強弱 CLV（30 分）＋ 1m VWAP 與順向 K 線佔比（20 分）＋ 有效波幅動能（10 分）。$\ge 68$ 較強、$42\text{–}67$ 一般、$<42$ 低信心。首 30 分鐘持平不鎖定不計分；收市結算平收歸跌。

## 4. 富途牛牛移植規範（雙版本分流）

| 目標版本 | 適用終端 | 核心技術約束與處理方式 | 
| ----- | ----- | ----- | 
| **麥語言主圖版** | 電腦 + 手機 App | 禁止變數自遞歸、均線週期須為常數。改以 `HHV/LLV` 滾動通道＋`BARSLAST` 模擬換邊；上位方向改以 **5 倍週期近似**；BOS 僅保留模式 1 靜態起點線；頂部 `NODRAW` 輸出狀態列。 | 
| **Python 指標版** | 僅電腦端 | 具備完整迴圈與狀態機，100% 還原單向棘輪、上位 K 線聚合真護盾、BOS 模式 2（1.8× 護欄）、雙箱＋嚴格遞進 1-Tick 2B、兩燭 Gap 修剪回補、滾動 VAH/POC/VAL 及手動列表 `AI_KEY_ZONES`。 | 

## 5. agy 開發與驗收 Checklist

1. **TradingView Pine Script v6 驗證：**

   * \[ \] 確認主腳本與 Phase 4 外掛於 Pine Editor 零警告編譯通過。

   * \[ \] 開啟 Bar Replay（重播模式）逐棒驗證：結構標籤、心心、2B、BOS 台階均喺收線後鎖定且不撤回。

   * \[ \] 貼入 `sample_ai_keylevels.md` 測試多市場分段、自動分色、撞牆預警，並由 `HSI1!` 切換至 `HK50` 核對 9 棒中位數點差平移。

   * \[ \] 驗證 Phase 4 外掛於 `1m / 3m / 5m / 15m` 之間切換時，同日開市價、鎖定方向與結算命中率完全一致。

2. **富途牛牛驗證：**

   * \[ \] 麥語言版設定 7 項參數（`LEVEL`, `LINE_MOD`, `MOM_LOCK`, `SHIELD`, `ORB_MODE`, `SHOW_BOX`, `SHOW_EXT`）並於手機端核對排版。

   * \[ \] Python 版按本地富途桌面端 API 確認 `plot()` 與行情序列名稱對接正常，將點狀訊號樣式改為圓點。