# Epidemic Data Visualization Skill 套件

組織內疫情資料視覺化指引的 AI agent skill 套件。相容於 Claude Code、Codex、Google Antigravity 等工具。

## 套件結構

```
epidemic-dataviz/
├── SKILL.md                          ← 主進入點（agent 一定會讀）
│
├── references/                       ← 各圖表類型詳細規範
│   ├── 01-bar-chart.md
│   ├── 02-line-chart.md
│   ├── 03-area-chart.md
│   ├── 04-stacked-chart.md
│   ├── 05-pie-chart.md
│   ├── 06-scatter-chart.md
│   ├── 07-histogram-boxplot.md
│   ├── 08-pyramid-chart.md
│   └── 09-choropleth-map.md
│
├── scripts/                          ← 可執行的 Python 程式 + R 色票模組
│   ├── epidemic_palette.py           ← 共用色票模組（可 import）
│   ├── epidemic_palette.R            ← R / ggplot2 版色票模組（色票值同 .py）
│   ├── chart_lint.py                 ← 圖表 lint：檢查 matplotlib 圖表是否符合指引
│   ├── update_skill.py               ← 版本檢查與同意後更新
│   ├── generate_examples.py          ← 一鍵產生所有範例 PNG
│   ├── generate_sample_data.py       ← 產生 12 個範例 CSV 資料集
│   ├── quickstart_with_sample_data.py ← 示範：讀資料 + 套用指引
│   └── opendata_examples.py          ← 真實資料示範：直接連線讀取疾管署開放資料（需網路）
│
├── tests/                            ← 自動化測試（93 案例）
│   ├── test_palette.py
│   ├── test_chart_lint.py            ← 圖表 lint 的測試
│   ├── test_update_skill.py          ← 版本檢查與更新的測試
│   ├── color_utils.py
│   └── README.md
│
├── assets/
│   ├── examples/                     ← 29 張標準範例 PNG（22 張圖表 + 7 張 M1/M2/M3）
│   │   ├── quickstart/               ← 4 張從 sample-data 產生的示範
│   │   └── opendata/                 ← 7 張用疾管署開放資料畫的真實資料範例 + 說明
│   └── sample-data/                  ← 12 個範例 CSV + 資料字典
│       ├── 01-daily-cases.csv
│       ├── 02-weekly-waves.csv
│       ├── ... (共 12 個 CSV)
│       ├── _manifest.json
│       └── README.md                 ← 完整資料字典
│
├── epidemic-dataviz-palette.csv      ← Excel 用色票對照表
└── epidemic-dataviz-theme.json       ← Power BI 主題檔
```

## 使用方式

### 對 AI agent（自動觸發）

把整包資料夾放到 agent 工具的 skills 目錄。當開發者問「幫我畫每日確診直條圖」、「做變異株比例圖」時，agent 會自動讀取相關內容並套用指引。

**Claude Code：**
```bash
# 全域使用
mkdir -p ~/.claude/skills/
cp -r epidemic-dataviz ~/.claude/skills/

# 或專案內使用
mkdir -p .claude/skills/
cp -r epidemic-dataviz .claude/skills/
```

**Google Antigravity / Codex：** 將整個資料夾放入該工具的 skills 路徑。

### 對人類使用者

#### 撰寫疫情圖表程式時

```python
import sys
sys.path.append("path/to/epidemic-dataviz/scripts")
from epidemic_palette import (
    PRIMARY, CATEGORICAL, LINE_COLORS, ACCENT, NEUTRAL,
    SEMANTIC, apply_style, trailing_ma,
)

apply_style()  # 一次套用所有 matplotlib 樣式
```

#### 產生所有範例圖

```bash
cd epidemic-dataviz/scripts
python generate_examples.py
# 輸出至 ../assets/examples/
```

#### 查詢特定圖表規範

直接打開 `references/` 中對應的 .md 檔閱讀。

#### 交付前檢查圖表（lint 與看圖自檢）

照規範寫程式，不保證畫出來的圖沒問題。交付前有兩道檢查，規則寫在 `SKILL.md` §9.1、§9.2，agent 會自動做；你自己畫圖時也可以用。

**1. 圖表 lint（只適用 matplotlib）**

```bash
python scripts/chart_lint.py my_chart.py      # 檢查這支腳本存的每一張圖，不必改程式
python scripts/chart_lint.py --rules          # 列出全部規則
```

它讀取實際的圖表物件，逐項核對量得出來的規則，只回報事實、不評美醜，也不會修改或擋下你的圖。結果分兩級：

| 級別 | 意思 | 例子 |
|------|------|------|
| **必修** | 規範明文要求或禁止，而且從圖上就能確定 | 直條圖 Y 軸沒有從 0 開始、用了色票以外的顏色、圓餅圖超過 4 片、上右邊框沒移除、日期用文字 |
| **需判斷** | 要知道資料的意義才能判斷，由畫圖的人決定 | 紅色是否真的是警示、橫條圖是否該排序、圖上沒有資料來源 |

「需判斷」的項目 agent 不會逐項回頭問你：它自己決定要修掉還是保留，保留的會在交付時用一兩句話告訴你是哪幾項、理由是什麼，你不同意可以要它改。

唯一會問你的是**資料來源**：agent 不知道來源時，不會把檔名填上去，也不會自己編一個，而是先不標、在交付時問你來源名稱與資料期間，再補上。

每張圖的輸出第一個字是結果：`pass:`（沒發現問題）、`warn:`（只有需判斷）、`fail:`（有必修）。有必修時結束代碼為 1，可以接在自己的流程裡。

**2. 看圖自檢（任何工具畫的圖都適用）**

lint 看不到標籤重疊、圖例蓋住資料、中文變成方框這類問題。所以 agent 交付前要打開輸出的圖檔實際看一次，先修最嚴重的問題再重畫，最多兩輪；修不完或環境無法看圖時，會在交付時直接告訴你。

**限制**：lint 只認得 matplotlib（含 seaborn 等以它為底的套件），R、Excel、Power BI 的圖只能靠看圖自檢。lint 通過只代表沒有違反那些規則，不代表圖表類型選得對。

## Progressive Disclosure 設計

本 skill 採三層揭露設計：

1. **第一層** — `SKILL.md` 的 metadata（description）：agent 永遠在 context，用以判斷是否觸發
2. **第二層** — `SKILL.md` 本文：觸發後 agent 載入，提供整體規範
3. **第三層** — `references/*.md`：依任務需要才讀取，提供深入細節

這避免一次塞入過多資訊，讓 agent 能根據實際需求調用對應檔案。

## 與其他格式的關係

本套件是「AI agent 工具用版本」。同一份指引另有：

（以下在完整 repo 的 `docs/` 下，不在 skill 資料夾內）

- `docs/guideline.html` — 完整互動式網頁版（人類閱讀）
- `docs/guideline.pdf` — 列印版（28 頁 A4）
- `docs/guideline.md` — Markdown 全文版（GitHub / Notion）

當組織需要更新指引時，建議**先修改 SKILL.md 與 references/**（agent 用），再同步至 HTML / PDF 版本。

**修改色票時的驗證流程：**

```bash
# 1. 在完整 repo 中:編輯 tokens/palette.json,再跑
#      python3 dev-tools/build_tokens.py
#    (scripts/epidemic_palette.py / .R 的色彩常數、CSV、JSON 都由它生成,
#     不要手改 GENERATED 區塊;tokens/ 與 dev-tools/ 屬 repo 層級)
# 2. 執行測試
cd tests/
python test_palette.py        # 或 pytest test_palette.py -v
# 3. 重新生成範例圖
cd ../scripts/
python generate_examples.py
```

測試會自動檢查 93 個案例：HEX 格式、WCAG 對比度、色覺障礙友善、移動平均正確性、跨檔案一致性（含 R／Quarto／Streamlit 交付檔）。詳見 `tests/README.md`。

## 版本

v1.3 · 2026.12 · 疫情分析應用版

### 版本檢查與更新

AI agent 每次使用本 skill 時會執行 `scripts/update_skill.py check`。腳本自己判斷是否到期,大約每 30 天才真的連網一次。規則寫在 `SKILL.md` 最後的「Version Check」。

**檢查**

- **做什麼**:對公開 repo 執行一次 `git ls-remote`,只讀取版本標籤清單,和 `SKILL.md` 開頭的 `metadata.version` 比較。有新版時,agent 會在完成你交辦的工作後告知,並詢問是否要更新
- **不做什麼**:不傳送你的資料或圖表內容;不會因為檢查失敗而影響畫圖
- **寫入什麼**:只有 skill 資料夾內的 `.last-update-check`(一行:日期 + 結果)
- **無法連外的環境**:檢查會靜默失敗,7 天後才再試,不影響使用

**更新(你同意後才會發生)**

你回答「好」之後,agent 執行 `scripts/update_skill.py apply vX.Y.Z`:

1. 從官方 repo 下載該版本標籤,確認內容確實是本 skill、版本號與標籤相符
2. 把目前安裝的整個 skill 資料夾備份到 `~/.epidemic-dataviz-backups/epidemic-dataviz-<舊版本>-<時間>/`
3. 以新版資料夾**整個取代**舊的。你在舊資料夾裡改過或加過的檔案不會帶到新版,但都在備份裡
4. 任何一步失敗就還原,已安裝的 skill 維持原狀

- 每一次更新都要你當下明確同意;同意只對那一個版本有效。排程或無人值守的執行不會更新,只會回報有新版
- 只從官方 repo 下載,不執行下載內容裡的程式
- 如果 skill 資料夾就是本 repo 的 git clone(維護者),腳本會拒絕覆寫,請用 `git pull`
- **還原舊版**:刪除現有資料夾,把備份複製回原位置即可。備份不會自動清除,確認新版沒問題後可自行刪除

**關閉提醒**:跟 agent 說「不要再提醒新版本」,或執行 `python3 scripts/update_skill.py off`(`on` 恢復)。

**自己動手**:也可以完全不透過 agent ── 到 [Releases](https://github.com/drhao/epi-dataviz-styleguide/releases) 下載新版,以其中 `skill/` 的內容取代原本安裝的資料夾。
