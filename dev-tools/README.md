# dev-tools/

維護這份規範時用的開發工具。**不是給規範使用者用的**——一般使用者只需要看 `docs/` 與 `skill/`。

## 工具一覽

| 工具 | 用途 | 何時使用 |
|------|------|---------|
| `build_tokens.py` | 從 `tokens/palette.json` 生成所有色票交付檔(Python / R / CSV / Power BI / Quarto / Streamlit) | 改了色票之後;`--check` 供 CI 使用 |
| `build_pdf.py` | 從 `docs/guideline.html` 重新生成 `docs/guideline.pdf` | 改了 HTML 之後 |
| `build_office_templates.py` | 從 `skill/assets/sample-data/` 生成 Excel/PPT 樣板 | 色票或範例資料調整後 |
| `build_slides_pdf.py` | 合併摘要 + 補充 slides,渲染兩個投影片 PDF(內部預覽) | 投影片內容調整後 |
| `check_drift.py` | 跨檔案一致性檢查 | 重大規範變動後（Level 3） |
| `chart.umd.js` | Chart.js 4.4.0 函式庫副本 | `build_pdf.py` / `build_slides_pdf.py` 共用 |

**Dev-only 依賴**(僅維護者執行 `dev-tools/` 內腳本時需要,**不影響 `skill/` runtime**;`build_tokens.py` 與 `check_drift.py` 只用標準函式庫,不需安裝任何東西):

```bash
pip install playwright openpyxl python-pptx
playwright install chromium
```

## build_tokens.py

`tokens/palette.json` 是色票的唯一權威源。本工具把它展開成各工具需要的格式,取代過去「改 Python 模組 → 手動同步 CSV / JSON → `cp` 到 `resources/`」的流程。只用標準函式庫(Python >= 3.8)。

```bash
python3 dev-tools/build_tokens.py           # 生成／覆寫交付檔
python3 dev-tools/build_tokens.py --check   # 只比對不寫檔;不一致則印出 diff 並 exit 1
```

**生成目標：**

| 檔案 | 方式 |
|------|------|
| `resources/palette.csv`、`skill/epidemic-dataviz-palette.csv` | 整檔(兩份內容相同) |
| `resources/powerbi-theme.json`、`skill/epidemic-dataviz-theme.json` | 整檔(兩份內容相同) |
| `skill/scripts/epidemic_palette.py` | 區塊 `palette`(全部色彩常數) |
| `skill/scripts/epidemic_palette.R` | 區塊 `palette`(全部 `EPI_*` 色彩常數) |
| `resources/quarto/_brand.yml` | 區塊 `palette` |
| `resources/quarto/epidemic.scss` | 區塊 `defaults`、`rules` |
| `resources/streamlit/config.toml` | 區塊 `theme` |

**區塊生成**只替換 `BEGIN GENERATED: <名稱>` 與 `END GENERATED: <名稱>` 兩行標記之間的內容,標記行與標記以外的手寫內容(函式、註解、字型設定)不動。標記遺失或不成對時腳本會報錯而不是猜。

**要改什麼去哪裡改：**

- 色值、CSV 的名稱與用途說明、Python 模組內的單色組合說明 → `tokens/palette.json`
- 哪個交付檔用哪個 token、區塊內的排版與段落註解、Power BI 的字型設定 → `build_tokens.py` 的 `render_*` 函式與樣板常數(樣板以 `{{primary.base}}`、`{{neutral.900}}`、`{{categorical.1}}` 這類點號路徑引用 token)
- 新增一個生成目標 → 在目標檔放好標記,再於 `build_all()` 登記

**token 檔內部驗證：**生成前會檢查 HEX 格式(大寫 6 碼)、色階級別完整(50…900),以及同一色值在不同角色間的一致性(`primary.base` = `primary_scale.500` = `categorical[0]`;`primary.light/dark/darker` = 主色階 300/600/800;各類別色階 500 = 該類別色)。它**不**檢查對比度、色覺障礙等規範承諾 ── 那是 `skill/tests/test_palette.py` 的工作,所以 build 之後一定要跑測試。

**設計取捨：**生成結果不含時間戳,同一份 token 永遠產生相同位元組,`--check` 才能在 CI 重現。`epidemic_palette.py` 的常數是生成出來的字面值,import 時不讀 JSON、不增加相依,`skill/` 資料夾可單獨複製使用。

**色票模組的函式不寫 HEX 字面值：**`epidemic_palette.py` 與 `epidemic_palette.R` 的函式(如 `theme_epi()`)要用顏色時,引用 GENERATED 區塊內的常數(`NEUTRAL["300"]`、`EPI_NEUTRAL[["300"]]`、`EPI_PRIMARY_DARKER`),所以改 token 後函式會跟著變。`check_drift.py` 會擋下區塊外帶引號的 HEX 字面值。

**尚未納入生成的色值**(仍需人工同步,改色票時留意)：`docs/` 與 `skill/SKILL.md` 等文件中的色值、`dev-tools/build_office_templates.py` 產出的 Office 樣板。

`generate_categorical_scales.py` 印出的色階是提案值:採用時把 HEX 填進 `tokens/palette.json` 的 `categorical_scales`,再跑本工具。

## build_pdf.py

把 `docs/guideline.html` 加上列印優化 CSS，輸出 A4 直式 PDF。

**首次使用需安裝依賴：**

```bash
pip install playwright
playwright install chromium
```

**執行：**

```bash
# 從 repo 根目錄
python dev-tools/build_pdf.py

# 或從本目錄
cd dev-tools && python build_pdf.py
```

**輸出：**`docs/guideline.pdf`（覆寫既有檔案）

**工作流程：**
1. 把 `chart.umd.js` 內嵌進 HTML（避免 PDF 渲染時受 CDN 阻擋影響）
2. 用 Playwright 載入嵌入版,套用列印 CSS
3. 等所有 Chart.js 圖表完成繪製
4. 輸出 PDF
5. 清掉暫存檔

**修改列印樣式：**直接編輯 `build_pdf.py` 內的 `PRINT_CSS` 常數。

## build_office_templates.py

從 `skill/assets/sample-data/` 與既有色票常數,生成 5 個 Excel 樣板 + 1 個 PowerPoint 樣板,輸出至 `resources/office-templates/`。

**首次使用需安裝依賴(dev-only):**

```bash
pip install openpyxl python-pptx
```

**執行:**

```bash
# 從 repo 根目錄
python dev-tools/build_office_templates.py
```

**輸出:**

| 檔案 | 圖表類型 | 配色模式 |
|------|---------|---------|
| `01-bar-daily-cases.xlsx` | 直條 + 7 日 MA | Pattern A |
| `02-line-three-waves.xlsx` | 折線(3 條) | Pattern B |
| `03-stacked-variants.xlsx` | 100% 堆疊 | Pattern B |
| `04-stacked-monochrome.xlsx` | 100% 堆疊 | **Pattern E**(重症在底) |
| `05-pie-age-distribution.xlsx` | 圓餅(5 組) | Pattern B |
| `epidemic-report-template.pptx` | 6 頁簡報 | 嵌入既有 PNG |

**何時重跑:**

- 修改 `skill/scripts/epidemic_palette.py` 的色票常數(主色、CATEGORICAL、MONOCHROME)
- 修改 `skill/assets/sample-data/` 中對應的 CSV 結構或數值
- 修改 `skill/assets/examples/` 中 PPT 嵌入的 PNG

腳本會把規範權威(`epidemic_palette.py`)的色票直接套用到 Excel/PPT,確保樣板永遠與規範一致。

## build_slides_pdf.py

把指引內容做成 16:9 投影片版 PDF。**目前為內部預覽,不對外推廣**。

**首次使用需安裝依賴(dev-only):**

```bash
pip install playwright
playwright install chromium
```

**執行:**

```bash
# 從 repo 根目錄。完整流程(產生 HTML + 渲染 PDF)
python dev-tools/build_slides_pdf.py

# 若 chromium 裝不下,只產生 HTML(可在本機瀏覽器手動列印 PDF)
python dev-tools/build_slides_pdf.py --html-only
```

**輸入(handwritten source):**

| 檔案 | 角色 |
|------|------|
| `docs/guideline-slides-summary.html` | 摘要版 14 張 slide(standalone,可直接打開瀏覽器預覽) |
| `docs/_slides-extra.html` | 完整版額外 10 張 slide(封面 + 8 補充 + 收尾) |
| `docs/_slides.css` | 共用樣式(主色標題列、色卡、圖表卡、頁尾) |

**輸出(generated artifact,不要手動編輯):**

| 檔案 | 內容 |
|------|------|
| `docs/guideline-slides-full.html` | 完整版 22 張(摘要 12 張核心 + 補充 8 張 + 完整封面/收尾) |
| `docs/guideline-slides-summary.pdf` | 摘要版 PDF(1280×720) |
| `docs/guideline-slides-full.pdf` | 完整版 PDF(1280×720) |

**合併規則**(寫在 `FULL_MANIFEST`):
- 完整版 = `extra[0]` 封面 + `summary[1:13]` 摘要 2-13 + `extra[1:9]` 補充 8 張 + `extra[9]` 完整收尾
- 頁碼由腳本自動填入,source HTML 內可寫死「NN / 14」或留 `__P__ / __T__` placeholder

**修改投影片內容**:
- 改摘要 slide 內文 → 直接編輯 `guideline-slides-summary.html`
- 改補充 slide 內文 → 直接編輯 `_slides-extra.html`
- 改完樣式 → 編輯 `_slides.css`
- 完成後重跑 `build_slides_pdf.py` 重生 HTML 與 PDF

## check_drift.py

掃描關鍵概念在各文件層級的覆蓋情況，找出規範變動後可能漏改的檔案。

**執行：**

```bash
python dev-tools/check_drift.py
```

**輸出：**

```
✓ Pattern E / 模式 E（單色色階）
✓ MONOCHROME 字典
...
通過 22/22

✓ 沒有過時用詞殘留

✓ 色票交付檔與 tokens/palette.json 一致

✓ test_palette.py 測試數:實際 84,文件中 21 處皆相符
...

✓ 所有檢查通過
```

**版本號同步：**以 `CHANGELOG.md` 最上面的 `## [X.Y.Z]` 為準,檢查 `skill/SKILL.md` 的 `metadata.version`、README badge、`SKILL-README.md`、`guideline.md`、`AGENTS.md` 是否一致。`metadata.version` 是 agent 版本檢查的比較基準,發版時不可漏改。

**新增檢查項目：**直接編輯 `check_drift.py` 的 `CHECKS` 列表。每個 `Check` 物件包含：

- `name` — 顯示名稱
- `keywords` — 任一出現即視為「有提及」
- `expected_in` — 必須出現的檔案清單
- `optional_in` — 出現也好沒出現也 OK
- `description` — 為什麼檢查這個

**新增黑名單用詞：**編輯 `DEPRECATED_TERMS` 列表，列出取代後不該再出現的舊用詞。

**文件數字檢查：**文件裡寫到的測試數、概念檢查數、標準範例 PNG 數,不靠人記,而是每次實際計算後比對:

| 數字 | 實際值怎麼算 |
|------|-------------|
| 測試數 | 以 `ast` 靜態解析 `skill/tests/test_palette.py`:`Test*` 類別內每個 `test_*` 算 1 個,`parametrize` 乘上參數個數(不需 matplotlib / pytest) |
| 概念檢查數 | `len(CHECKS)` |
| 範例 PNG 數 | `skill/assets/examples/*.png` 的檔案數(不含 `_drafts/`、`dont-vs-do/`) |

掃描範圍是 `COUNT_SCAN_GLOBS`(README、AGENTS、CONTRIBUTING、`skill/` 與 `docs/` 的 md / html、CI workflow);`CHANGELOG.md` 與 `docs/rfcs/` 記錄的是當時的數字,不掃。數字不符時會列出檔案、行號與原文,照著改即可。文件若用了新的寫法(例如「N 項測試」),在 `COUNT_CLAIMS` 對應項目補一條 regex;某一項完全比對不到任何文件時也會失敗,避免 pattern 悄悄失效。

**生成檔同步檢查：**等同 `build_tokens.py --check`(直接呼叫其比對邏輯),讓只跑 `check_drift.py` 的人也能發現手改了生成內容。另外檢查 `epidemic_palette.py` / `.R` 在 GENERATED 區塊之外沒有帶引號的 HEX 字面值(註解不算),避免函式裡寫死的色值脫離 token。

**Exit codes：**
- `0` = 所有檢查通過
- `1` = 有檢查項目失敗（適合用於 CI hook 或 pre-commit）

## chart.umd.js

Chart.js 4.4.0 的 UMD bundle，從 [npmjs](https://www.npmjs.com/package/chart.js/v/4.4.0) 下載。

**用途：** `build_pdf.py` 把這個檔案內嵌進 HTML，避免渲染 PDF 時受 CDN 影響（沙箱環境常擋 CDN）。

**更新 Chart.js 版本：**
1. 從 npm 下載新版 `chart.umd.js`
2. 替換本檔案
3. 同步更新 `docs/guideline.html` 內的 `<script src="...chart.js@X.Y.Z...">` 版本號
4. 同步更新 `build_pdf.py` 內 `CHARTJS_CDN_PATTERN` 字串
5. 重跑 `python dev-tools/build_pdf.py` 驗證仍正常

## 為什麼這些工具不放在 skill/scripts/？

`skill/scripts/` 是**規範的一部分**——使用本指引的人會引用、執行裡面的腳本（如 `epidemic_palette.py`、`generate_examples.py`）。

`dev-tools/` 是**規範維護者的工具**——只有在改規範本身、重新生成 PDF、檢查跨檔案一致性時才用到。一般使用者完全不需要碰。

兩者用途完全不同，所以分開放。
