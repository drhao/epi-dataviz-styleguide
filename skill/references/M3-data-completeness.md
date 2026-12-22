---
status: active
rfc: 2026-12-01-data-completeness
since: 2026-12-22
promoted: 2026-12-22
---

# M3 · 資料完整性 Modifier

> 對應 RFC:[2026-12-01](../../docs/rfcs/2026-12-01-data-completeness.md)
>
> **本規範為 modifier**,套在既有時序圖(直條 / 折線 / 區域 / 堆疊)上,**不創新獨立 pattern**。處理「圖上的數字不等於真實數字,且原因不是統計抽樣誤差」的兩種情況:尾端因通報延遲尚未完整、序列中間有缺值。

## 定位

M3 與 M1(不確定性)、M2(small multiples)並列,可同時套用:

- **M1 vs M3**:有統計區間可畫(預測、nowcast、抽樣 CI)→ M1;沒有區間、只是資料還沒到齊或根本沒有 → M3。兩者視覺語彙刻意不同(M1 用填充帶與 error bar;M3 用淺階 / 降低不透明度 / 虛線 + 界線)
- **M2 相容**:每個 panel 可獨立套用 M3,界線可各不相同;樣式意義在圖層級圖例說明一次

## 觸發條件 ── M3 是 opt-in

**預設不套用**。只在下列情況套用:

- **使用者明確要求**,或在需求中提到通報延遲、資料未完整、初步資料、缺值
- **資料本身有明確提示**:欄位或中繼資料標示初步 / 未定案(如 `provisional`、`is_final`、「初步」「暫定」)、資料說明載明延遲,或序列中有 `NaN` / 空值

沒有上述提示時,**不主動套用,也不需要詢問**。畫完圖後可以用一句話提醒「若尾端資料尚未完整,可加上標示(需提供天數)」,但非必要。

**界線天數一律由使用者或資料提供**。延遲長短依疾病、通報管道、統計基準日(通報日 / 發病日)而異,本規範與 agent 都不設預設值。

## 適用情境

- 時序資料**尾端**因通報延遲尚未完整,且製圖者能給出界線
- 時序資料**中間**有缺值(未通報、系統中斷、停止監測)

## 不適用情境

- **有統計區間的估計值**(nowcast、預測、抽樣 CI)→ M1
- **真實為 0 的觀測值** → 照常畫 0,不標示為缺值
- **已定案的歷史資料**
- **非時序的類別比較圖**(排名、圓餅、金字塔)
- **資料品質疑慮**(定義變更、口徑不一)→ 用文字註腳,不用 M3 的視覺語彙

## 規則 ── 尾端未完整(通報延遲)

1. **必須區分**:未完整區段不可與完整區段用相同樣式一路畫到最後一期
2. **直條**:未完整區段改用**該序列同色系的淺階**(主色序列用 `PRIMARY_LIGHT` `#B4C9B1`;其他類別色用 `CATEGORICAL_SCALES` 的 300 級)
   - **Pattern E(單色色階)圖表**:淺色已代表「序數較低」,不可再換成更淺的色階。改為**各層維持原色、降低不透明度**(alpha 0.45),各層深淺順序因此保留
   - **黑白輸出**:不另定樣式,以規則 5 的界線與文字標註為準
   - **不使用斜紋**(視覺上過於割裂)
3. **折線**:未完整區段改虛線(`linestyle=(0, (4, 3))`),顏色不變
4. **移動平均線**:未完整區段**優先改為虛線延伸**,線寬略減(2.5 → 2),圖例獨立列出並註明「含未完整資料」
   - **可接受的替代**:在界線處截斷,末端加圓點。適用於尾端偏低幅度很大、虛線仍強烈暗示下降的情況
   - 同一份報告內擇一並保持一致
5. **界線標註**:交界處畫垂直細線(`NEUTRAL.500`,1px 虛線)並加文字;**不可只靠顏色或線型差異傳達**。文字採標準句型:
   - 中文:「近 N 日資料尚未完整」/「近 N 週資料尚未完整」
   - 英文:"Last N days incomplete" / "Last N weeks incomplete"
   - 可在句後補原因,如「(通報延遲)」
   - **不可使用未說明範圍的模糊用語**,如「初步資料」「僅供參考」
6. **圖例**:未完整樣式在圖例中獨立列出(如「每日新增(尚未完整)」)
7. **文字結論**:標題、副標、註腳不得依據未完整區段下趨勢結論(如「疫情趨緩」「已過高峰」)
8. **不可刪除未完整區段來迴避標示**:若選擇不呈現,須在註腳明示資料截止日與截斷原因
9. **不使用強調色**:未完整區段不用紅 / 橙系標示,避免被讀成警示

## 規則 ── 序列中間缺值

10. **折線必須斷開**,不可連線跨過缺值;斷點兩端加圓點標記
11. **不可以 0 代替缺值**;資料中以 `NaN` / `None` 表示,不以 0 或前值填補
12. **直條留空**
13. **標註缺值區間**:極淺中性色背景帶(`NEUTRAL.100`)+ 文字說明原因(如「無資料(系統轉換)」)
14. **移動平均**:窗口內含缺值時,該期移動平均亦為缺值(`trailing_ma()` 已如此實作),線段隨之斷開

## 輔助函式

`scripts/epidemic_palette.py`(R 版 `epidemic_palette.R` 有同名函式):

| 函式 | 用途 |
|---|---|
| `split_incomplete(values, k)` | 把序列切成 `(完整段, 未完整段)`,不涉及繪圖 |
| `mark_incomplete(ax, start, label=None, n=None, unit="日")` | 畫界線與文字標註;給 `n` 時自動組成標準句型。`label` 與 `n` 至少給一個 |
| `trailing_ma(data, window, decimals)` | 窗口含 `None` / `NaN` 時該期回傳 `NaN` |

樣式切換(淺階、降低不透明度、虛線)由呼叫端處理,見下方範例。

## 程式碼範例

### 每日直條 + 移動平均,尾端未完整

```python
from datetime import timedelta
from epidemic_palette import (
    PRIMARY, PRIMARY_LIGHT, PRIMARY_DARKER,
    apply_style, trailing_ma, format_date_axis_daily,
    split_incomplete, mark_incomplete,
)
apply_style()

k = 7                                   # 由使用者或資料提供,不設預設值
ma = trailing_ma(list(daily), 7)
d_ok, d_inc = split_incomplete(dates, k)
v_ok, v_inc = split_incomplete(list(daily), k)

ax.bar(d_ok, v_ok, color=PRIMARY, width=0.75, label="每日新增")
ax.bar(d_inc, v_inc, color=PRIMARY_LIGHT, width=0.75, label="每日新增(尚未完整)")
ax.plot(dates[:-k], ma[:-k], color=PRIMARY_DARKER, linewidth=2.5,
        label="7 日移動平均")
ax.plot(dates[-k-1:], ma[-k-1:], color=PRIMARY_DARKER, linewidth=2,
        linestyle=(0, (4, 3)), label="7 日移動平均(含未完整資料)")

# 界線放在兩根直條之間
mark_incomplete(ax, d_inc[0] - timedelta(hours=12), n=k)
```

### 序列中間缺值

```python
vals[11:15] = float("nan")              # 缺值用 NaN,不用 0
ma = trailing_ma(list(vals), 4, decimals=1)   # 窗口含缺值 → NaN,線段自動斷開

ax.plot(weeks, vals, color=NEUTRAL["400"], linewidth=1.5, label="每週通報數")
ax.plot(weeks, ma, color=PRIMARY_DARK, linewidth=2.5, label="4 週移動平均")
ax.axvspan(x0, x1, color=NEUTRAL["100"], zorder=0)
ax.text(mid, y, "無資料\n(系統轉換)", ha="center", va="center",
        fontsize=9, color=NEUTRAL["600"])
```

### Pattern E 單色堆疊 ── 各層原色降低不透明度

```python
for (name, share), color in zip(layers, MONOCHROME["scale_3"][::-1]):  # 最深在底
    v = total * share
    ax.bar(x[:-k], v[:-k], bottom=bottom[:-k], color=color, width=0.65, label=name)
    ax.bar(x[-k:], v[-k:], bottom=bottom[-k:], color=color, alpha=0.45, width=0.65)
    # 背景有格線時,改用「與白色混色」的等效實色,避免格線從半透明直條透出
    bottom += v
mark_incomplete(ax, n - k - 0.5, n=k, unit="週")
```

## 工具支援

- **Python(matplotlib)/ R(ggplot2)/ Chart.js**:完整支援
- **Excel**:淺色與內建圖樣填滿皆可行;界線以輔助數列或圖形物件標示
- **Power BI**:把未完整區段拆成獨立數列,套用淺階色或較高透明度;界線以常數線標示

## 常見錯誤

| ✗ DON'T | ✓ DO |
|---|---|
| 未完整資料與完整資料同樣式畫到最後一天 | 淺階直條 / 虛線 + 界線與文字標註 |
| 標題寫「疫情趨緩」,依據是尾端未完整區段 | 不對未完整區段下趨勢結論 |
| 只在註腳寫「近期資料可能不完整」 | 圖形本身帶訊號,標註說明範圍 |
| 用紅 / 橙色標示未完整區段 | 用同色系淺階,不用強調色 |
| 單色色階圖把未完整區段換成更淺的色階 | 各層維持原色、降低不透明度 |
| 用斜紋標示未完整區段 | 淺階或降低不透明度 + 界線標註 |
| 折線直接連過缺值 | 斷開並加端點標記 |
| 缺值以 0 代替 | 用 `NaN`,直條留空 |
| 有預測區間卻用 M3 的淺色帶過 | 有區間 → M1 |
| 沒有任何提示就對所有時序圖加標示 | M3 為 opt-in |

## 範例圖(`assets/examples/`)

- `m3a-completeness-daily-incomplete.png` ── 每日直條 + 移動平均,尾端未完整
- `m3b-completeness-missing-values.png` ── 每週折線 + 移動平均,中間缺值
- `m3c-completeness-mono-alpha.png` ── Pattern E 單色堆疊,各層原色降低不透明度

由 `scripts/generate_examples.py` 的 `data_completeness_examples()` 生成。RFC 定稿前的候選對照圖保留在 `assets/examples/_drafts/m3-completeness-{A,B,C}-*.png` 作為決策紀錄。

## 與其他 references 的關係

- **`01-bar-chart.md` / `02-line-chart.md` / `03-area-chart.md` / `04-stacked-chart.md`**:時序圖尾端未完整或中間缺值時套用本規範
- **`10-monochrome-usage.md`**:Pattern E 圖表套 M3 時,各層維持原色、降低不透明度(規則 2)
- **`09-choropleth-map.md`**:既有「灰色 = 無資料」規則不變,與本規範的缺值語彙一致
- **`M1-uncertainty-modifier.md`**:有統計區間 → M1;無區間、資料未到齊 → M3
- **`M2-small-multiples.md`**:每 panel 可獨立套用 M3
