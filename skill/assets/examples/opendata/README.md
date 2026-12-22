# 真實資料範例（疾管署開放資料）

這 7 張圖由 `skill/scripts/opendata_examples.py` 產生。資料**不放在本 repo**：腳本執行時向疾管署開放資料目錄（<https://data.cdc.gov.tw>）查出資料集的 CSV 網址，直接從該網址讀取並即時彙總，不存檔。

> 這裡的數字是**真實監測統計**。本指引其餘範例（`assets/examples/` 的 29 張與 `assets/sample-data/`）的資料全部是虛構的。

## 這些圖是哪一天的資料

圖檔是 2026/12/22 那次執行的結果，每張圖底都標有資料更新日期。開放資料每日更新、近期數字會回補修正，所以**重新執行後圖會改變**（焦點年、最新一週、未完整的月份都跟著資料走）。

## 圖與資料集

| 圖 | 圖表類型 | 資料集（目錄的 name） | 授權 |
|---|---|---|---|
| `od-01-ili-year-over-year.png` | 同期比較折線（焦點年 vs 前三年） | `hi-outpatient-emergency-visit-influenza-like-illness` | CC0 |
| `od-02-ili-six-cities.png` | 小倍數圖（M2，六都） | 同上 | CC0 |
| `od-03-enterovirus-heatmap.png` | 熱力圖（年 × 週） | `hi-outpatient-emergency-visit-enteroviral-infection` | CC0 |
| `od-04-dengue-epidemic-curve.png` | 流行曲線（每週直條） | `aagstable-weekly-dengue` | CC BY 4.0 |
| `od-05-dengue-city-ranking.png` | 橫條排名 | `aagstable-dengue` | CC BY 4.0 |
| `od-06-dengue-pyramid.png` | 人口金字塔（年齡 × 性別） | `aagstable-dengue` | CC BY 4.0 |
| `od-07-dengue-imported-incomplete.png` | 每月直條 + 資料完整性標示（M3） | `aagstable-dengue` | CC BY 4.0 |

資料提供者：衛生福利部疾病管制署。資料集頁面為 `https://data.cdc.gov.tw/dataset/<name>`；授權以該頁面所載為準。

## 真實資料才會遇到的事

虛構資料很乾淨，真實資料不是。這幾張圖各示範一部分：

- **資料來源要寫到查得到原始檔**：發布機關、資料集名稱、日期基準、資料更新日期。檔名不是資料來源。
- **數字的定義要標明**：門診不含急診；確定病例依發病日；含不含境外移入。
- **週資料換算成日期**：疾管署的流行病學週不是 ISO 週（週日起算，第 1 週是包含 1 月 4 日的那一週）。腳本的 `epi_week_start()` 已與官方年週對照表 2010–2027 年逐週比對一致。
- **春節會造成斷點**：春節週診所休診，門診總人次驟降，就診占比出現尖峰。這不是疫情變化，要在圖上標註（od-01、od-02）。
- **當月還沒結束**：最新一個月只涵蓋到資料更新日，直接畫會被讀成「下降」。od-07 用 M3 的淺階直條與界線標註；資料更新日剛好是月底時不標。
- **沒有病例的週、月不會出現在確定病例表裡**：要自己補 0，否則時間軸會缺一段。
- **占比比人次穩定**：連假、颱風假會讓就診人次整體下降，所以 od-01 到 od-03 畫的是「每千門診人次」。

## 重新產生

```bash
cd skill/scripts
python3 opendata_examples.py                 # 只畫圖
python3 chart_lint.py opendata_examples.py   # 畫圖並檢查
```

需要網路。`data.cdc.gov.tw` 與 `od.cdc.gov.tw` 不接受部分境外網路的連線，連不上時腳本會說明並以結束代碼 2 結束；因此這組範例**不在自動測試（CI）範圍內**。

lint 會對 od-05 回報一項「需判斷」（橫條未依數值排序）：前 8 名由大到小排，「其他縣市」合併列固定放最後，這是刻意的。
