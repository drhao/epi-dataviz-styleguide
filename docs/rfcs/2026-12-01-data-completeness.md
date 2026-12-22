# RFC 2026-12-01: 資料完整性 modifier(M3)

- **作者**: Dr. Hao
- **提案日期**: 2026-12-22
- **狀態**: **Active**(2026-12-22 採納)
- **目標版本**: 下一個 MINOR 版(v1.2,版本號待維護者發版時確定)

## Context · 為什麼需要這個規範

疫情監測資料有一個其他領域少見的特性:**最近幾天(或幾週)的數字幾乎一定偏低**。病例從發病、就醫、檢驗到通報需要時間,越接近今日的資料越不完整,之後會被陸續補登上修。

本指引目前完全沒有規範這件事,結果是:

- 依現行規範畫出的「每日新增 + 7 日移動平均」圖,尾端會呈現一段陡降,讀者(包含長官與媒體)很自然讀成「疫情反轉」。這是疫情圖表最常見、後果也最嚴重的誤讀
- 移動平均線會把未完整資料一起平均進去,讓假的下降趨勢看起來更平滑可信
- AI agent 依 skill 畫圖時不會主動處理,因為 decision tree 裡沒有這一步
- 另一個相關缺口:序列中間的**缺值**(未通報、系統中斷、停止監測)沒有規範,實務上常見「直接連線跨過」或「以 0 代替」兩種誤導做法。M1 規範已明文將此列為「另一條規範,待另開 RFC」(`M1-uncertainty-modifier.md` 不適用情境)

兩者本質相同 ── **圖上的數字不等於真實數字,且原因不是統計抽樣誤差** ── 因此合併為一個 modifier。

### Real use cases

1. **每日 / 每週法定傳染病通報圖**:截至製圖日的通報數,最近數日因通報延遲偏低。不同疾病延遲差異很大(急性且快篩普及的疾病可能僅數日;需實驗室確診或有潛伏期回溯的疾病可達數週)
2. **依發病日統計的流行曲線**:以發病日為 X 軸時,近期發病者有相當比例尚未被診斷通報,尾端偏低的幅度比依通報日統計更大
3. **死亡 / 重症監測**:死亡通報與死因判定延遲更長,最近數週的死亡數常在一個月後仍被上修
4. **監測系統中斷或轉換**:系統改版、定點醫療院所更替、連假停止通報,造成序列中間有數日至數週無資料
5. **停止監測後恢復**:某指標暫停蒐集一段時間後恢復,中間不是 0 而是未知

## Proposal · 規範草案

### 定位

**M3 是 modifier,不是新 pattern、不是新圖表類型**。它套在既有的時序圖(直條、折線、區域、堆疊)上,與 M1(不確定性)、M2(small multiples)並列,可同時套用。

**規範只定義「怎麼畫」,不定義「幾天算未完整」**。界線依疾病、通報管道、統計基準日(通報日 / 發病日)而異,由製圖者依資料來源給定。規範要求的是:**一旦製圖者宣告存在未完整區段,就必須依本規範在圖上明示**。

**M3 是 opt-in**:預設不套用,由使用者要求或資料本身的明確提示觸發(見「觸發條件」)。

### 適用情境

- 時序資料的**尾端**因通報延遲尚未完整,且製圖者能給出界線(日期或期數)
- 時序資料**中間**有缺值(未通報、系統中斷、停止監測)
- 面量圖 / 熱力圖中的無資料格(既有 `09-choropleth-map.md` 已有「灰色 = 無資料」規則,M3 將其納入同一套語彙,不改變既有做法)

### 不適用情境

- **有統計區間可畫的估計值**(nowcast 模型輸出、預測、抽樣 CI)→ 走 **M1**。M3 處理的是「沒有區間可畫,只知道還沒到齊」
- **真實為 0 的觀測值**(該日確實 0 例)→ 照常畫 0,不標示為缺值
- **已定案的歷史資料** → 不套用
- **非時序的類別比較圖**(排名、圓餅、金字塔)中個別類別無資料 → 屬一般標註問題,不在 M3 範圍
- **資料品質疑慮**(定義變更、口徑不一)→ 用文字註腳說明,不用 M3 的視覺語彙,避免稀釋「未完整」的訊號

### 邊界案例

- **同時有 nowcast 與未完整原始值**:原始未完整直條套 M3;nowcast 估計線與區間套 M1;兩者可疊在同一張圖,界線標註共用
- **界線不確定**(新興疾病,尚無延遲分布資料):仍須標示,採保守(較長)界線,並在註腳說明為暫定
- **每週資料僅最後一期未完整**:規則相同,即使只有 1 根直條也要區分樣式並標註
- **累計圖(area)**:累計值的尾端同樣偏低,套用相同規則(尾段改虛線 + 界線標註)
- **M2 多 panel 且各 panel 界線不同**(不同疾病並列):各 panel 各自畫界線;樣式意義在圖層級圖例說明一次
- **短暫缺值(單一資料點)**:仍須斷線,不可內插連線;標註可簡化為一個符號加註腳

### 觸發條件(v3 定稿)

M3 **預設不套用**。AI agent 與製圖者只在下列情況套用:

- **使用者明確要求**,或在需求中提到通報延遲、資料未完整、初步資料、缺值等
- **資料本身有明確提示**:欄位或中繼資料標示初步 / 未定案(如 `provisional`、`is_final`、「初步」「暫定」),資料說明文件載明延遲,或序列中有 `NaN` / 空值(缺值規則 10-14 於此情況直接適用)

沒有上述提示時,agent **不主動套用,也不需要詢問**。畫完圖後 agent 可以選擇用一句話提醒「若尾端資料尚未完整,可加上標示(需提供天數)」,但這不是必要步驟。

界線天數**一律由使用者或資料提供**,規範與 agent 都不設預設值。

### 規則細節 ── 尾端未完整(通報延遲)

1. **必須區分**:未完整區段不可與完整區段使用相同樣式一路畫到最後一期
2. **直條**:未完整區段的直條改用**該序列同色系的淺階**(主色序列用 `PRIMARY_LIGHT` `#B4C9B1`;其他類別色用其 `CATEGORICAL_SCALES` 的 300 級)── 候選 A1,v2 定稿
   - **Pattern E(單色色階)圖表**:淺色已代表「序數較低」,不可再換成更淺的色階。改為**各層維持原色、降低不透明度**(alpha 0.45),各層的深淺順序因此保留(v4 定稿;原 v2 的斜紋例外已撤回 ── 視覺上過於割裂)
   - **黑白輸出**:不另定樣式,以規則 5 的界線與文字標註為準
3. **折線**:未完整區段改虛線(`linestyle=(0, (4, 3))`),顏色不變
4. **移動平均線**:在未完整區段**優先改為虛線延伸**(候選 B2,v2 定稿),線寬略減(2.5 → 2),且圖例須獨立列出並註明「含未完整資料」
   - **可接受的替代**:在界線處截斷,末端加圓點標記(候選 B1)。適用於未完整區段的偏低幅度很大、虛線仍會強烈暗示下降趨勢的情況
   - 兩種做法都必須搭配規則 5 的界線標註;同一份報告內應擇一並保持一致
5. **界線標註**:在完整與未完整交界處畫垂直細線(`NEUTRAL.500`,1px 虛線),並加文字標註;**不可只靠顏色或線型差異傳達**。文字採標準句型(v3 定稿):
   - 中文:「近 N 日資料尚未完整」;每週資料用「近 N 週資料尚未完整」
   - 英文:"Last N days incomplete" / "Last N weeks incomplete"
   - 可在句後補原因,如「(通報延遲)」
   - **不可使用未說明範圍的模糊用語**,如「初步資料」「僅供參考」
6. **圖例**:未完整樣式須在圖例中獨立列出(如「每日新增(尚未完整)」)
7. **文字結論**:標題、副標、註腳不得依據未完整區段下趨勢結論(如「疫情趨緩」「已過高峰」)
8. **不可刪除未完整區段來迴避標示**:若選擇不呈現未完整資料,須在註腳明示資料截止日與截斷原因
9. **紅色仍僅用於警示**:未完整區段不使用強調色家族(紅 / 橙)標示,避免被讀成警示

### 規則細節 ── 序列中間缺值

10. **折線必須斷開**,不可連線跨過缺值區間;斷點兩端加圓點標記使端點明確
11. **不可以 0 代替缺值**;資料中以 `NaN` / `None` 表示,不以 0 或前值填補
12. **直條留空**,不畫高度為 0 的直條以外的替代物
13. **標註缺值區間**:以極淺中性色背景帶(`NEUTRAL.100`)標出區間,並加文字說明原因(如「無資料(系統轉換)」)
14. **移動平均**:窗口內含缺值時,該期移動平均亦視為缺值(不以較短窗口硬算),線段隨之斷開

### 與 M1 / M2 的關係

15. **M1 與 M3 的分工**:有區間 → M1;沒有區間、只是未到齊 → M3。兩者可並用,且視覺語彙刻意不同(M1 用填充帶,M3 用淺階 / 降低不透明度 / 虛線 + 界線)
16. **M2 相容**:每個 panel 可獨立套用 M3;共用圖例只說明一次樣式意義

### 程式碼範例

```python
from epidemic_palette import (
    PRIMARY, PRIMARY_LIGHT, PRIMARY_DARKER, NEUTRAL,
    apply_style, trailing_ma, format_date_axis_daily,
)
apply_style()

k = 7                      # 未完整期數:依疾病與通報管道由製圖者給定
ma = trailing_ma(list(daily), 7)

# 完整區段:照常
ax.bar(dates[:-k], daily[:-k], color=PRIMARY, width=0.75, label="每日新增")
ax.plot(dates[:-k], ma[:-k], color=PRIMARY_DARKER, linewidth=2.5,
        label="7 日移動平均")

# 未完整區段:淺階直條(A1)+ 虛線移動平均(B2,優先做法)
ax.bar(dates[-k:], daily[-k:], color=PRIMARY_LIGHT, width=0.75,
       label="每日新增(尚未完整)")
ax.plot(dates[-k-1:], ma[-k-1:], color=PRIMARY_DARKER, linewidth=2,
        linestyle=(0, (4, 3)), label="7 日移動平均(含未完整資料)")

# 界線 + 文字標註
ax.axvline(dates[-k], color=NEUTRAL["500"], linewidth=1, linestyle=(0, (4, 3)))
ax.text(dates[-k], ax.get_ylim()[1], f" 近 {k} 日資料尚未完整",
        ha="left", va="top", fontsize=9, color=NEUTRAL["700"])
```

候選對照圖的完整生成程式:`skill/assets/examples/_drafts/generate_m3_drafts.py`。

### 候選對照圖(v2 已定稿 A1 + B2,B1 為可接受替代)

| 圖 | 檔案 | 待決定 |
|---|---|---|
| A | `skill/assets/examples/_drafts/m3-completeness-A-bar-fill-options.png` | 直條樣式:A1 淺色 / A2 斜紋 / A3 淺色 + 斜紋 |
| B | `skill/assets/examples/_drafts/m3-completeness-B-ma-options.png` | 移動平均:B1 截斷 / B2 虛線延伸(左欄為未標示的 DON'T 對照) |
| C | `skill/assets/examples/_drafts/m3-completeness-C-missing-values.png` | 缺值:兩種 DON'T vs DO |

### 輔助函式(Pilot 已實作)

職責分開的兩個函式,樣式切換留給呼叫端依 reference 範例處理:

```python
def mark_incomplete(ax, start, label=None, n=None, unit="日"):
    """在 start(日期或 x 值)畫界線並加文字標註。不改動既有圖形元素,任何圖表皆可用。
    給 n 時自動組成標準句型「近 N 日資料尚未完整」;label 與 n 至少給一個,否則拋錯。"""

def split_incomplete(values, k):
    """把序列切成 (完整段, 未完整段) 回傳,不涉及繪圖。k 為未完整期數。"""
```

`trailing_ma()` 的缺值行為已補完(規則 14):窗口內含 `None` / `NaN` 時該期回傳 `NaN`;無缺值時行為不變。

皆僅使用 matplotlib / 標準函式庫,不新增 runtime 相依。R 版提供對應函式。

### 工具支援範圍

- **Python(matplotlib)/ R(ggplot2)/ Chart.js**:完整支援
- **Excel**:淺色與內建圖樣填滿皆可行,界線以輔助數列或圖形物件標示
- **Power BI**:把未完整區段拆成獨立數列,套用淺階色或較高透明度即可,不需要特別的降級做法。界線以常數線標示

## Affected existing rules · 對既有規範的影響盤點

### Patterns(A/B/C/D/E)

- [x] 不影響任何既有 pattern。M3 沿用該序列既有顏色的淺階與線型變化,不引入新色、不改變配色順序
- 註:Pattern E(單色色階)中淺色已用來表示「序數較低」。在 Pattern E 圖上若把未完整區段換成更淺的色階,會與序數語意衝突 → **Pattern E 圖表套 M3 時各層維持原色、降低不透明度**(規則 2)。v2 曾定為斜紋,v4 撤回

### 9 種圖表 references

| Reference | 受影響? | 需要更新? |
|---|---|---|
| 01-bar-chart.md | 是(每日 / 每週直條為主場) | 採納後補 cross-link 與一句提示 |
| 02-line-chart.md | 是(趨勢線尾端、缺值斷線) | 採納後補 cross-link |
| 03-area-chart.md | 是(累計圖尾端) | 採納後補 cross-link |
| 04-stacked-chart.md | 是(堆疊時序的尾端) | 採納後補 cross-link;須說明堆疊各層同步切換樣式 |
| 05-pie-chart.md | 否 | 否 |
| 06-scatter-chart.md | 否 | 否 |
| 07-histogram-boxplot.md | 否 | 否 |
| 08-pyramid-chart.md | 否 | 否 |
| 09-choropleth-map.md | 輕微(既有「灰色 = 無資料」納入同一語彙) | 採納後補 cross-link,既有規則不變 |
| 10-monochrome-usage.md | 是(淺色語意衝突,見上) | 採納後補「Pattern E + M3:各層原色降低不透明度」 |
| M1-uncertainty-modifier.md | 是(分工界定) | 採納後將「缺值標示,待另開」改為指向 M3 |
| M2-small-multiples.md | 輕微(相容性說明) | 採納後補一句相容性 |

### SKILL.md decision tree

- [ ] 不變
- [x] 新增分支:Quick Decision Tree 在 M1(step 5)之後、M2(step 6)之前新增一步 ── 「若使用者要求,或資料明確標示未完整 / 含缺值 → 套用資料完整性 modifier → §4.8」。措辭須明示 opt-in,避免 agent 對所有時序圖主動套用
- [ ] 修改既有分支

**Pilot 階段不更新 decision tree**(依 CONTRIBUTING Stage 2)。

### 其他

- `trailing_ma()`:規則 14 要求窗口含缺值時回傳缺值。現行實作對 `None` / `NaN` 輸入沒有定義行為(`None` 會拋錯,`NaN` 會傳染)。採納時需明確化並補測試 ── 屬行為補完,非 BREAKING
- 與「trailing 7 日移動平均」設計決策不衝突:M3 不改變演算法,只規範未完整區段的呈現

## Regression check · 對既有範例的回歸驗證

M3 只在「製圖者宣告存在未完整區段或缺值」時啟動。既有範例皆為虛構的完整資料,因此沒有任何一張在新規範下違規。

| 既有項目 | 在新規範下的狀態 |
|---|---|
| 01a-bar-single-focus.png | keep(非時序) |
| 01b-bar-daily-with-ma.png | keep(虛構完整資料);採納後建議在 reference 文字加一句「實務上尾端通常需套 M3」 |
| 01c-bar-horizontal-ranking.png | keep(非時序) |
| 02a-line-focus-vs-average.png | keep(年度資料,已定案) |
| 02b-line-multi-metric.png | keep |
| 02c-line-year-over-year.png | keep;當年度線的尾端為 M3 典型適用處,可作為採納後的示範延伸 |
| 03a-area-cumulative.png | keep |
| 03b-area-multi-series.png | keep |
| 04a-stacked-100-percent.png | keep |
| 04b-stacked-horizontal.png | keep(非時序) |
| 04c-grouped-bar.png | keep(非時序) |
| 05a-pie-standard.png | keep(不適用) |
| 05b-donut-with-center.png | keep(不適用) |
| 06a-scatter-correlation.png | keep(不適用) |
| 06b-bubble-3rd-dimension.png | keep(不適用) |
| 07a-histogram.png | keep(不適用) |
| 07b-boxplot.png | keep(不適用) |
| 08-pyramid.png | keep(不適用) |
| 09-choropleth-heatmap.png | keep(既有無資料規則不變) |
| 10a-mono-stacked-severity.png | keep(非時序) |
| 10b-mono-line-waves.png | keep |
| 10c-mono-area-doses.png | keep |
| m1a-uncertainty-trailing-band.png | keep(預測段屬 M1;觀測段尾端若未完整可並用 M3) |
| m1b-uncertainty-errorbar-asymmetric.png | keep(不適用) |
| m2a-small-multiples-cities.png | keep |
| m2b-small-multiples-yearly-with-uncertainty.png | keep |

**統計**:keep 26 / adjust 0 / waive 0 / break 0。

投影片與 `guideline.html` 內的 Chart.js 範例同理,皆為完整虛構資料,不受影響。

## Trade-offs · 取捨

- **好處**:
  - 直接處理疫情圖表最常見的誤讀來源
  - 補上 M1 已自承的缺口,三個 modifier 的分工完整(M1 統計不確定、M2 版面、M3 資料完整性)
  - 規範不綁定天數,適用於延遲特性不同的各種疾病
- **犧牲**:
  - 圖面多一層視覺元素(淺階、界線、標註),與「清晰優先、移除裝飾」原則有張力 ── 但此處的元素承載必要資訊,不屬裝飾
  - 製圖者必須知道並給出界線,增加製圖前的判斷負擔
  - opt-in 意味著製圖者未宣告時圖表不會有任何標示 ── 規範不替製圖者判斷資料是否完整
  - 規範無法機器驗證「製圖者是否誠實宣告」,只能驗證「宣告後是否正確呈現」
- **為何選這個方向(而非 alternatives)**:保留未完整資料並明確標示,比隱藏它更誠實,也讓讀者看得到最新狀況;做成 modifier 則不需要為每種圖表類型各寫一套規則

## Alternatives considered · 評估過的其他方向

1. **一律截掉未完整區段不畫**:否決。讀者失去最新資訊,且「截到哪一天」本身未被揭露時同樣是誤導。保留為規則 8 的允許選項(須註腳明示)
2. **規範寫死天數(如固定最近 7 日)**:否決。延遲依疾病與通報管道差異很大,固定值對多數疾病不是太長就是太短
3. **併入 M1,當作一種不確定性**:否決。M1 的視覺語彙(填充帶、error bar)需要上下界,未完整資料沒有上下界可畫;硬畫會偽造出不存在的統計區間
4. **要求一律用 nowcast 補正後再畫**:否決。超出視覺化規範的範圍,且多數製圖者沒有 nowcast 模型。有 nowcast 時走 M1 + M3 並用
5. **用強調色(橙 / 紅)標示未完整區段**:否決。違反「紅色僅警示」鐵則,且會被讀成異常警示
6. **只加文字註腳、不改圖形樣式**:否決。註腳常被忽略或在截圖轉傳時被裁掉;圖形本身必須自帶訊號

## Open questions · 未解的問題

採納前需釐清的事項:

1. ~~候選 A:直條樣式~~ ── **v2 已定**:A1 淺色為預設。**v4 修訂**:不使用斜紋;Pattern E 改為各層原色降低不透明度
2. ~~候選 B:移動平均線~~ ── **v2 已定**:B2 虛線延伸優先,B1 截斷為可接受替代
3. ~~AI agent 的觸發條件~~ ── **v3 已定**:opt-in,預設不套用也不詢問;由使用者要求或資料明確提示觸發;天數不設預設值
4. ~~各工具的實作可行性~~ ── **v3 已定**:Power BI 的 Pattern E 圖表以「最淺填色 + 深色外框」降級,並以界線與文字標註為主要訊號
5. ~~輔助函式的範圍~~ ── **v3 已定**:`mark_incomplete()` + `split_incomplete()` 兩個函式,樣式切換留給呼叫端
6. ~~界線文字的標準用語~~ ── **v3 已定**:規定句型(中英文),禁用模糊用語

**目前無未解問題**,可進入 Pilot。

## Decision · 決策狀態

- [x] **Draft**   ── 對話討論中(v1-v3)
- [x] **Pilot**   ── 試行:references 寫好但 `status: draft`,SKILL.md decision tree 不更新
- [x] **Active**  ── 正式採納(2026-12-22):走完 L1→L2→L3,SKILL.md 更新,寫進 CHANGELOG
- [ ] **Withdrawn** ── 撤回(原因記錄在下方)

### 修訂紀錄

- **v1(2026-12-22)**:初稿。已確認方向:(1) 界線依疾病而異,規範只定義視覺形式;(2) 類別色票維持現狀,不因本 RFC 調整。候選 A / B 待視覺對照定稿
- **v2(2026-12-22)**:依視覺對照定稿 ── 直條採 A1 淺色(Pattern E 與黑白輸出例外用斜紋);移動平均線優先採 B2 虛線延伸,B1 截斷為可接受替代。Open questions 1、2 結案,餘 4 題
- **v3(2026-12-22)**:其餘 4 題結案 ── (1) M3 為 opt-in,預設不套用、不詢問、不設預設天數;(2) Power BI 的 Pattern E 圖表以最淺填色 + 外框降級;(3) 輔助函式拆為 `mark_incomplete()` 與 `split_incomplete()`;(4) 界線文字規定句型。新增「觸發條件」「工具支援範圍」兩段
- **Pilot(2026-12-22)**:進入試行。新增 `skill/references/M3-data-completeness.md`(`status: draft`);實作 `split_incomplete()`、`mark_incomplete()` 與 `trailing_ma()` 缺值行為(Python + R)及 9 個測試;新增 3 張 Pilot 範例(`m3a` / `m3b` / `m3c`)。`mark_incomplete()` 較 v3 草案多了 `n`、`unit` 參數以產生標準句型。SKILL.md decision tree 依流程暫不更新
- **v4(2026-12-22,Pilot 中修訂)**:**撤回斜紋**。看過 Pilot 範例後判定斜紋在圖面上過於割裂。Pattern E 圖表改為各層維持原色、降低不透明度(alpha 0.45);黑白輸出不另定樣式,以界線與文字標註為準;Power BI 不再需要降級做法。`m3c` 範例重畫並更名為 `m3c-completeness-mono-alpha.png`
- **Active(2026-12-22)**:Pilot 範例經維護者目視確認後定案,同日採納。走完 L1 → L2 → L3:`SKILL.md` decision tree 新增 opt-in 分支與 §4.8;reference 改 `status: active`;01 / 02 / 03 / 04 / 09 / 10 / M1 / M2 補 cross-link;`docs/guideline.{md,html,pdf}` 新增章節;範例移至 `skill/assets/examples/`,生成程式併入 `generate_examples.py`
