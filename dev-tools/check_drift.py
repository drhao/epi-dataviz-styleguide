"""
check_drift.py — 跨檔案一致性檢查工具

掃描 repo 內各層級文件,檢查關鍵概念是否在應出現的所有地方都出現了。
這是 CONTRIBUTING.md 「Level 3 變動」階段四「跨文件 grep」的自動化版本。

執行方式（從 repo 根目錄）：
    python dev-tools/check_drift.py

或從 dev-tools/ 目錄：
    cd dev-tools && python check_drift.py

除了概念覆蓋與過時用詞,另外兩項是「用實際值驗證」:
    - 生成檔同步:呼叫 build_tokens.py 的比對邏輯,確認色票交付檔與
      tokens/palette.json 一致(等同 `build_tokens.py --check`)
    - 文件數字:實際計算測試數、概念檢查數、範例 PNG 數,比對各文件中寫到的數字

回傳 exit code:
    0 = 全部檢查通過
    1 = 有檢查項目失敗（顯示哪些檔案缺漏）
"""
from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path


# ============== 路徑設定 ==============
HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent


# ============== 三層文件定義 ==============
# 修改任何規範時,變動應該在這三層中對應的檔案都出現

L1_AUTHORITY = [   # AI agent 規範權威源
    "skill/SKILL.md",
    # references/ 為按需查閱,某些概念可能只出現在特定圖表規範中
]

L1_REFERENCES = [  # 圖表類型詳細規範（可選擇性檢查）
    "skill/references/01-bar-chart.md",
    "skill/references/02-line-chart.md",
    "skill/references/03-area-chart.md",
    "skill/references/04-stacked-chart.md",
    "skill/references/05-pie-chart.md",
    "skill/references/06-scatter-chart.md",
    "skill/references/07-histogram-boxplot.md",
    "skill/references/08-pyramid-chart.md",
    "skill/references/09-choropleth-map.md",
    "skill/references/10-monochrome-usage.md",
]

L2_HUMAN_DOCS = [  # 人類閱讀層
    "docs/guideline.md",
    "docs/guideline.html",
    # guideline.pdf 是從 HTML 生成,不單獨檢查
]

L3_PUBLIC = [      # 對外展示層
    "docs/index.html",
]


@dataclass
class Check:
    """單一檢查項目"""
    name: str                          # 檢查名稱
    keywords: list[str]                # 要找的關鍵字
    expected_in: list[str]             # 預期出現的檔案路徑列表
    description: str = ""              # 為什麼檢查這個
    optional_in: list[str] = field(default_factory=list)  # 出現也好,沒出現也 OK
    match_all: bool = False            # True = 每個關鍵字都要出現（值級一致性）；False = 任一出現即可


# ============== 檢查項目定義 ==============
# 新增規範時,在這裡加入對應的 Check,確保未來變動不會漏改

CHECKS = [
    Check(
        name="Pattern E / 模式 E（單色色階）",
        # SKILL.md 用英文 "Pattern E",中文文件用「模式 E」,部分用「單色色階」
        keywords=[
            "Pattern E", "模式 E", "PATTERN E",
            "monochrome", "Monochrome", "MONOCHROME", "單色色階", "單色 ",
        ],
        expected_in=[
            "skill/SKILL.md",
            "skill/references/10-monochrome-usage.md",
            "docs/guideline.md",
            "docs/guideline.html",
            "docs/index.html",
        ],
        description="單色色階配色模式必須在三層文件都有對應描述",
    ),
    Check(
        name="MONOCHROME 字典",
        keywords=["MONOCHROME", "MONO.scale", "MONO.focus"],
        expected_in=[
            "skill/scripts/epidemic_palette.py",
            "skill/SKILL.md",
            "skill/references/10-monochrome-usage.md",
            "skill/scripts/generate_examples.py",
        ],
        description="MONOCHROME 字典應在 Python 模組定義,並在 SKILL/references 文件化",
        optional_in=["docs/guideline.html"],  # HTML 中用 MONO 簡寫
    ),
    Check(
        name="主色 #739A6D",
        keywords=["#739A6D", "#739a6d"],
        expected_in=[
            "skill/scripts/epidemic_palette.py",
            "skill/scripts/epidemic_palette.R",
            "skill/SKILL.md",
            "docs/guideline.md",
            "docs/guideline.html",
            "docs/index.html",
            "resources/palette.csv",
            "resources/quarto/_brand.yml",
            "resources/quarto/epidemic.scss",
            "resources/streamlit/config.toml",
        ],
        description="主色 HEX 必須在所有色彩定義檔中一致出現（含 R / Quarto / Streamlit 交付檔）",
    ),
    Check(
        name="R / ggplot2 色票模組（epidemic_palette.R）",
        # R 支援的權威是實際模組檔，文件層以 theme_epi / scale_fill_epi 指稱
        keywords=["epidemic_palette.R", "theme_epi", "scale_fill_epi"],
        expected_in=[
            "skill/scripts/epidemic_palette.R",
            "skill/SKILL.md",
            "skill/SKILL-README.md",
            "docs/guideline.md",
            "docs/guideline.html",
            "README.md",
            "CHANGELOG.md",
        ],
        description="R / ggplot2 色票模組應在權威源、人類文件與對外文件一致出現",
    ),
    Check(
        name="Quarto 支援（_brand.yml / SCSS）",
        keywords=["Quarto", "_brand.yml", "epidemic.scss"],
        expected_in=[
            "resources/quarto/_brand.yml",
            "resources/quarto/epidemic.scss",
            "resources/quarto/README.md",
            "skill/SKILL.md",
            "docs/guideline.md",
            "docs/guideline.html",
            "README.md",
            "CHANGELOG.md",
        ],
        description="Quarto 工具支援必須在交付檔與各層文件一致出現",
    ),
    Check(
        name="Streamlit 支援（config.toml）",
        keywords=["Streamlit", "streamlit"],
        expected_in=[
            "resources/streamlit/config.toml",
            "resources/streamlit/README.md",
            "skill/SKILL.md",
            "docs/guideline.md",
            "docs/guideline.html",
            "README.md",
            "CHANGELOG.md",
        ],
        description="Streamlit 工具支援必須在交付檔與各層文件一致出現",
    ),
    Check(
        name="類別配色完整一致（R / Quarto 交付檔，值級）",
        # 全部 6 個類別 HEX 都必須出現，避免非主色（藍/黃/鴨綠/銅/梅）悄悄漂移。
        # config.toml 僅宣告主色，故不納入此檢查。
        keywords=[
            "#739A6D", "#587A9D", "#C8A041",
            "#49888D", "#916E46", "#955F71",
        ],
        match_all=True,
        expected_in=[
            "skill/scripts/epidemic_palette.R",
            "resources/quarto/_brand.yml",
            "resources/quarto/epidemic.scss",
        ],
        description=(
            "6 個類別配色 HEX 必須完整出現在 R / Quarto 交付檔。"
            "check_drift 對其他交付檔僅驗主色出現,此項補上值級一致性,"
            "與 test_palette.py 對 PowerBI 的逐色比對等強度。"
        ),
    ),
    Check(
        name="紅色僅警示（不可作類別色）",
        # SKILL.md 用 "Alert Red" / "warning only",中文用「紅色」「警示」
        keywords=[
            "紅色", "Alert Red", "alert_red", "ALERT_RED",
            "warning only", "for alerts", "exclusively for alerts",
        ],
        expected_in=[
            "skill/SKILL.md",
            "docs/guideline.md",
            "docs/guideline.html",
            "docs/index.html",
        ],
        description="紅色警示用途規範必須在三層文件都明示",
    ),
    Check(
        name="Trailing 7 日移動平均",
        # 移動平均主要規範在 01-bar-chart.md(每日新增直條加 MA 線)
        keywords=[
            "trailing_ma", "trailing 7",
            "i-6 到 i", "i-6 to i", "本日含前 6",
        ],
        expected_in=[
            "skill/SKILL.md",
            "skill/references/01-bar-chart.md",
            "skill/scripts/epidemic_palette.py",
            "docs/guideline.md",
            "docs/guideline.html",
        ],
        description="移動平均採 trailing 7 日(本日含前 6 日)的規範必須在多處提及",
    ),
    Check(
        name="Y 軸誠實呈現(直條必從零,折線視情境)",
        # SKILL.md §4.4 區分:Bar MUST start at zero; Line preferred but optional
        keywords=[
            "Y 軸", "Y-axis", "從零開始", "beginAtZero",
            "start at zero", "從 0 開始", "zero baseline",
            "直條圖 Y 軸",  # 精細化後的常見寫法
        ],
        expected_in=[
            "skill/SKILL.md",
            "docs/guideline.md",
            "docs/guideline.html",
            "docs/index.html",
        ],
        description=(
            "直條必從零(鐵則),折線/區域 zero baseline preferred but optional。"
            "若變化才是訊息(Rt、相對風險等),折線可從合理 lower bound 起算但須註明。"
        ),
    ),
    Check(
        name="WCAG AA 對比",
        keywords=["WCAG", "對比", "4.5:1", "3:1", "contrast"],
        expected_in=[
            "skill/SKILL.md",
            "docs/guideline.md",
            "docs/guideline.html",
            "docs/index.html",
            "skill/tests/test_palette.py",
        ],
        description="WCAG 無障礙標準必須在規範與測試中都覆蓋",
    ),
    Check(
        name="Office 樣板(內部,暫不對外發布)",
        keywords=["office-templates", "office_templates", "build_office_templates"],
        expected_in=[
            "skill/SKILL.md",
            "dev-tools/README.md",
            "CHANGELOG.md",
        ],
        description=(
            "Office 樣板目前僅供內部迭代,對外文件(README、docs/*)不應宣傳。"
            "若決定對外發布,把 README.md / docs/guideline.html / docs/index.html "
            "等加進 expected_in 並同步更新文件。"
        ),
    ),
    Check(
        name="投影片版指引",
        keywords=[
            "guideline-slides", "build_slides_pdf",
            "投影片版", "投影片摘要", "投影片完整",
            "slide-format", "slides-summary", "slides-full",
        ],
        expected_in=[
            "README.md",
            "skill/SKILL.md",
            "docs/index.html",
            "dev-tools/README.md",
            "CHANGELOG.md",
        ],
        description=(
            "投影片版 PDF(摘要 14 張 + 完整 22 張)為對外發布交付物,"
            "使用者面向文件(README、docs/index.html)與內部維護文件"
            "(SKILL.md、dev-tools/README.md、CHANGELOG.md)都應提及。"
        ),
    ),
    Check(
        name="聯絡資訊（Dr. Hao）",
        keywords=["Dr. Hao", "dr.hao.tw@gmail.com"],
        expected_in=[
            "README.md",
            "CONTRIBUTING.md",
            "docs/guideline.md",
            "docs/guideline.html",
            "docs/index.html",
        ],
        description="維護者聯絡資訊應在所有面向使用者的文件出現",
    ),
    Check(
        name="不確定性視覺化 modifier(M1)",
        keywords=[
            "M1-uncertainty-modifier",
            "uncertainty modifier",
            "不確定性視覺化",
            "預測區間",
            "PRIMARY_LIGHT, alpha",  # 漸層帶實作 signature
        ],
        expected_in=[
            "skill/SKILL.md",
            "skill/references/M1-uncertainty-modifier.md",
            "skill/references/02-line-chart.md",
            "skill/references/03-area-chart.md",
            "skill/references/01-bar-chart.md",
            "skill/references/06-scatter-chart.md",
            "skill/scripts/generate_examples.py",
            "CHANGELOG.md",
        ],
        description=(
            "M1 不確定性視覺化 modifier(RFC 2026-06-01,2026-06-09 採納為 Active)"
            "規範本身在 M1-uncertainty-modifier.md,SKILL.md decision tree 有對應分支,"
            "01/02/03/06 references 應有 cross-link 段。"
        ),
    ),
    Check(
        name="資料完整性 modifier(M3)",
        keywords=[
            "M3-data-completeness",
            "資料完整性",
            "mark_incomplete",
            "data completeness modifier",
            "Data Completeness Modifier",
        ],
        expected_in=[
            "skill/SKILL.md",
            "skill/references/M3-data-completeness.md",
            "skill/references/01-bar-chart.md",
            "skill/references/02-line-chart.md",
            "skill/references/03-area-chart.md",
            "skill/references/04-stacked-chart.md",
            "skill/references/10-monochrome-usage.md",
            "skill/references/M1-uncertainty-modifier.md",
            "skill/references/M2-small-multiples.md",
            "skill/scripts/epidemic_palette.py",
            "skill/scripts/epidemic_palette.R",
            "skill/scripts/generate_examples.py",
            "docs/guideline.md",
            "docs/guideline.html",
            "CHANGELOG.md",
        ],
        description=(
            "M3 資料完整性 modifier(RFC 2026-12-01,2026-12-22 採納為 Active)。"
            "規範本身在 M3-data-completeness.md,SKILL.md decision tree 有 opt-in 分支,"
            "01/02/03/04/10/M1/M2 references 應有 cross-link,"
            "輔助函式 split_incomplete() / mark_incomplete() 在 Python 與 R 模組。"
        ),
    ),
    Check(
        name="Small multiples layout modifier(M2)",
        keywords=[
            "M2-small-multiples",
            "small multiples",
            "Small multiples",
            "並排比較",
            "sharex=True, sharey=True",  # 規則 1+2 實作 signature
        ],
        expected_in=[
            "skill/SKILL.md",
            "skill/references/M2-small-multiples.md",
            "skill/references/02-line-chart.md",
            "skill/references/03-area-chart.md",
            "skill/references/01-bar-chart.md",
            "skill/references/M1-uncertainty-modifier.md",
            "skill/scripts/generate_examples.py",
            "CHANGELOG.md",
        ],
        description=(
            "M2 small multiples 版面 modifier(RFC 2026-06-02,2026-06-09 採納為 Active)"
            "規範本身在 M2-small-multiples.md,SKILL.md decision tree 有對應分支,"
            "02/03/01/M1 references 應有 cross-link 段。"
        ),
    ),
    Check(
        name="互動式 chart 決策樹 widget",
        keywords=[
            "chart-wizard",
            "WIZ_DATA",
            "Chart selection wizard",
            "不知道用什麼圖",
        ],
        expected_in=[
            "docs/index.html",
            "CHANGELOG.md",
        ],
        description=(
            "docs/index.html SECTION 03 內嵌 JS widget,2 階段 decision tree "
            "推薦 chart type + Pattern + reference。對應 SKILL.md §3 文字版 "
            "decision tree 的互動版。"
        ),
    ),
    Check(
        name="5 分鐘入門 by role(quickstart)",
        keywords=[
            "quickstart-by-role",
            "5 分鐘入門",
            "⚡ 5 分鐘",
        ],
        expected_in=[
            "docs/quickstart-by-role.md",
            "docs/index.html",
            "README.md",
            "CHANGELOG.md",
        ],
        description=(
            "依角色分流的 5 分鐘入門文件(設計師 / 工程師 / PM / 長官)。"
            "docs/index.html SECTION 02 與 audience cards、README.md 使用情境表"
            "應有 cross-link 指向 quickstart-by-role.md。"
        ),
    ),
    Check(
        name="Do/Don't 對照範例庫",
        keywords=[
            "dont-vs-do",
            "generate_dont_vs_do",
            "視覺對照圖",  # 各 reference cross-link 用語
        ],
        expected_in=[
            "skill/SKILL.md",
            "skill/scripts/generate_dont_vs_do.py",
            "skill/assets/examples/dont-vs-do/README.md",
            "skill/references/01-bar-chart.md",
            "skill/references/02-line-chart.md",
            "skill/references/05-pie-chart.md",
            "skill/references/M2-small-multiples.md",
            "docs/dont-vs-do.html",  # 線上展示頁
            "docs/guideline.html",   # Ch.9 callout 連結到展示頁
            "docs/index.html",       # 設計師卡片入口
            "CHANGELOG.md",
        ],
        description=(
            "Do/Don't 對照範例庫(L2 教學補充)。8 對 ✗/✓ 並排 PNG,"
            "對應既有規則。SKILL.md 提及目錄、各 reference 的「常見錯誤」"
            "段補 cross-link、生成腳本 + README + CHANGELOG 紀錄。"
        ),
    ),
    Check(
        name="類別色完整 10 級色階(CATEGORICAL_SCALES)",
        keywords=[
            "CATEGORICAL_SCALES",
            "SLATE_SCALE", "MUSTARD_SCALE", "TEAL_SCALE",
            "BRONZE_SCALE", "PLUM_SCALE",
            "EPI_CATEGORICAL_SCALES",  # R 版
            "Slate Scale", "Mustard Scale", "Teal Scale",
            "Bronze Scale", "Plum Scale",  # palette.csv Group 名
            "categorical-scales", "categorical scales",  # 通用提及
        ],
        expected_in=[
            "skill/scripts/epidemic_palette.py",
            "skill/scripts/epidemic_palette.R",
            "skill/SKILL.md",
            "docs/guideline.md",
            "resources/palette.csv",
            "CHANGELOG.md",
        ],
        optional_in=[
            "dev-tools/generate_categorical_scales.py",  # 生成工具,自動 import
        ],
        description=(
            "6 個類別色各自的完整 10 級色階(對應 PRIMARY_SCALE 結構),"
            "500 級必為 CATEGORICAL 對應 base。生成腳本與規範權威源、"
            "R 版、palette.csv、文件層應同步。"
        ),
    ),
    Check(
        name="重症在底（單色堆疊原則）",
        # SKILL.md 用英文 "darkest color at the base"
        keywords=[
            "重症在底", "最深色放底", "darkest at base",
            "darkest color at the base", "深色放在底", "stack base",
        ],
        expected_in=[
            "skill/SKILL.md",
            "skill/references/10-monochrome-usage.md",
            "docs/guideline.html",  # chart11 chart-meta 中提及
        ],
        description="單色堆疊「最深色放底部」規範應在規範與範例中提及",
    ),
]


# ============== 過時用詞檢查（黑名單）==============
# 當規範演進時,某些用詞被取代,確保舊用詞已全部移除

DEPRECATED_TERMS = [
    {
        "term": "centered_ma",
        "reason": "移動平均規範改為 trailing 7 日(本日含前 6 日),函式重命名為 trailing_ma()",
        "scope": ["**/*.md", "**/*.html", "**/*.py"],
    },
    {
        "term": "i-3 到 i+3",
        "reason": "centered MA 已改為 trailing(i-6 到 i)",
        "scope": ["**/*.md", "**/*.html", "**/*.py"],
    },
    {
        "term": "公部門",
        "reason": "所有說明文字不特別點明使用者身份;改用「正式報告/對外溝通/組織」等中性詞",
        "scope": ["**/*.md", "**/*.html", "**/*.py"],
    },
    {
        "term": "font-style: italic",
        "reason": "本指引網頁不使用斜體;HTML 與 CSS 一律避免",
        "scope": ["**/*.html", "**/*.css"],
    },
    {
        "term": "font-style:italic",
        "reason": "本指引網頁不使用斜體;HTML 與 CSS 一律避免",
        "scope": ["**/*.html", "**/*.css"],
    },
    {
        "term": "資料治理小組",
        "reason": "已取代為 Dr. Hao 聯絡資訊（2026.05 更新）",
        "scope": ["**/*.md", "**/*.html"],
    },
    {
        "term": "YOUR_ORG",
        "reason": "佔位符,應替換為實際 organization（drhao）",
        "scope": ["**/*.md", "**/*.html"],
    },
    {
        "term": "YOUR_USERNAME",
        "reason": "佔位符,應替換為實際 username",
        "scope": ["**/*.md", "**/*.html"],
    },
]


# ============== Reference frontmatter / RFC 試行狀態 ==============

def parse_frontmatter(path: Path) -> dict:
    """簡單 YAML frontmatter 解析(只支援 key: value 單行欄位)。"""
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
        return {}
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end < 0:
        return {}
    body = text[4:end]
    result = {}
    for line in body.splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            result[k.strip()] = v.strip()
    return result


def report_draft_references() -> list[tuple[str, str]]:
    """列出 skill/references/ 內 status: draft 的規範。

    沒有 frontmatter 的 reference 視為 active(向後相容 pre-RFC 既有規範)。
    """
    refs_dir = REPO_ROOT / "skill" / "references"
    drafts = []
    if not refs_dir.exists():
        return drafts
    for md in sorted(refs_dir.glob("*.md")):
        fm = parse_frontmatter(md)
        if fm.get("status", "active").lower() == "draft":
            drafts.append((
                str(md.relative_to(REPO_ROOT)),
                fm.get("rfc", "?"),
            ))
    return drafts


# ============== 文件數字檢查(以實際值驗證) ==============
# 文件裡會寫到「84 個測試」「21 drift checks」「26 張範例 PNG」這類數字。
# 這裡不維護「正確數字」的清單,而是每次實際計算,再比對文件中的宣稱。
# 新增測試 / Check / 範例圖後,本檢查會指出哪些檔案的哪一行需要更新。

def count_palette_tests() -> int:
    """靜態計算 test_palette.py 的測試案例數(parametrize 逐一展開)。

    用 ast 解析而不 import,所以不需要 matplotlib / pytest。
    計數規則與 test_palette.py 的 `_run_without_pytest()` 及 pytest 一致:
    Test* 類別內每個 test_* 方法算 1 個,有 @pytest.mark.parametrize 則乘上參數個數。
    """
    path = REPO_ROOT / "skill" / "tests" / "test_palette.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    total = 0
    for node in tree.body:
        if not (isinstance(node, ast.ClassDef) and node.name.startswith("Test")):
            continue
        for item in node.body:
            if not (isinstance(item, ast.FunctionDef) and item.name.startswith("test_")):
                continue
            cases = 1
            for deco in item.decorator_list:
                if (isinstance(deco, ast.Call)
                        and isinstance(deco.func, ast.Attribute)
                        and deco.func.attr == "parametrize"):
                    values = deco.args[1]
                    if not isinstance(values, (ast.List, ast.Tuple)):
                        raise ValueError(
                            f"{item.name}: parametrize 的參數不是 list/tuple 字面值,"
                            "無法靜態計數,請更新 count_palette_tests()"
                        )
                    cases *= len(values.elts)
            total += cases
    return total


def count_example_pngs() -> int:
    """skill/assets/examples/ 頂層的標準範例 PNG 數(不含 _drafts/、dont-vs-do/)。"""
    return len(list((REPO_ROOT / "skill" / "assets" / "examples").glob("*.png")))


# 掃描範圍:會寫到這些數字的「現況描述」文件。
# CHANGELOG.md 與 docs/rfcs/ 記錄的是當時的數字,屬歷史紀錄,不掃。
COUNT_SCAN_GLOBS = [
    "README.md", "AGENTS.md", "CONTRIBUTING.md",
    "skill/*.md", "skill/tests/*.md", "skill/references/*.md",
    "docs/*.md", "docs/*.html",
    "dev-tools/README.md",
    ".github/workflows/*.yml",
]

# 每個 pattern 的所有擷取群組都必須等於實際值。
# 新增一種寫法時,在對應項目加一條 regex 即可。
COUNT_CLAIMS = [
    {
        "label": "test_palette.py 測試數",
        "actual": count_palette_tests,
        "patterns": [
            r"(\d+) 個(?:自動化)?測試(?!類別)",     # 84 個測試 / 84 個自動化測試 / 84 個測試案例
            r"自動化測試（(\d+) 案例）",
            r"檢查 (\d+) 個案例",
            r"(\d+) 個 palette",                   # CI workflow 註解
            r"(\d+) automated tests",
            r"(\d+) tests\b",
            r"✓ (\d+)\s+✗ 0",                      # 期望輸出範例
        ],
    },
    {
        "label": "check_drift.py 概念覆蓋檢查數",
        "actual": lambda: len(CHECKS),
        "patterns": [
            r"(\d+) drift checks",
            r"(\d+) 個跨文件概念",
            r"(\d+)/(\d+) 概念覆蓋",
            r"通過 (\d+)/(\d+)",                   # 輸出範例
        ],
    },
    {
        "label": "標準範例 PNG 數(skill/assets/examples/*.png)",
        "actual": count_example_pngs,
        "patterns": [
            r"(\d+) 張(?:標準)?範例 PNG",
        ],
    },
]


def check_documented_counts() -> list[dict]:
    """回傳每個數字項目的 {label, actual, found, mismatches[(檔案, 行號, 該行文字)]}。"""
    files = sorted({p for g in COUNT_SCAN_GLOBS for p in REPO_ROOT.glob(g)})
    results = []
    for claim in COUNT_CLAIMS:
        actual = claim["actual"]()
        found = 0
        mismatches = []
        for path in files:
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (UnicodeDecodeError, IsADirectoryError):
                continue
            for lineno, line in enumerate(lines, 1):
                for pattern in claim["patterns"]:
                    for m in re.finditer(pattern, line):
                        found += 1
                        if any(int(g) != actual for g in m.groups()):
                            mismatches.append((
                                str(path.relative_to(REPO_ROOT)), lineno,
                                m.group(0),
                            ))
        results.append({
            "label": claim["label"], "actual": actual,
            "found": found, "mismatches": mismatches,
        })
    return results


# ============== 版本號同步 ==============
# CHANGELOG 最上面的已發布版本是權威值;以下各處必須與它一致。
# SKILL.md 的 metadata.version 會被「Version Check」拿去和遠端 tag 比較,
# 發版時漏改會讓所有使用者一直收到(或永遠收不到)更新提醒。
VERSION_CLAIMS = [
    # (檔案, regex, 取 "full" = X.Y.Z 或 "minor" = X.Y)
    ("skill/SKILL.md", r'^\s*version:\s*"?(\d+\.\d+\.\d+)"?\s*$', "full"),
    ("README.md", r"badge/version-(\d+\.\d+)-", "minor"),
    ("skill/SKILL-README.md", r"^v(\d+\.\d+) · ", "minor"),
    ("docs/guideline.md", r"Version (\d+\.\d+) · ", "minor"),
    ("AGENTS.md", r"版本對應 v(\d+\.\d+)", "minor"),
]


def latest_released_version() -> str:
    """CHANGELOG.md 第一個 `## [X.Y.Z]` 標題的版本號。"""
    text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(r"^## \[(\d+\.\d+\.\d+)\]", text, re.MULTILINE)
    if not m:
        raise SystemExit("✗ CHANGELOG.md 找不到 `## [X.Y.Z]` 版本標題")
    return m.group(1)


def check_version_sync() -> tuple[str, list[str]]:
    """回傳 (CHANGELOG 最新版本, 不一致說明列表)。"""
    latest = latest_released_version()
    expected = {"full": latest, "minor": latest.rsplit(".", 1)[0]}
    problems = []
    for relpath, pattern, kind in VERSION_CLAIMS:
        text = (REPO_ROOT / relpath).read_text(encoding="utf-8")
        found = re.findall(pattern, text, re.MULTILINE)
        if not found:
            problems.append(f"{relpath}:找不到版本號(pattern 可能已失效)")
        for v in found:
            if v != expected[kind]:
                problems.append(f"{relpath}:寫 {v},應為 {expected[kind]}")
    return latest, problems


def check_generated_files() -> tuple[list[str], dict[str, str]]:
    """色票交付檔是否與 tokens/palette.json 一致(委派給 build_tokens.py)。"""
    sys.path.insert(0, str(HERE))
    import build_tokens
    return build_tokens.check()


# 色票模組中,色值只能出現在 GENERATED 區塊;函式要用顏色時引用區塊內的常數
# (Python:NEUTRAL["300"];R:EPI_NEUTRAL[["300"]])。這樣改 token 後函式會跟著變。
HEX_LITERAL_FREE_MODULES = [
    "skill/scripts/epidemic_palette.py",
    "skill/scripts/epidemic_palette.R",
]


def find_hex_outside_generated() -> list[tuple[str, int, str]]:
    """回傳色票模組 GENERATED 區塊之外的 HEX 字面值:[(檔案, 行號, 色值)]。

    只抓程式碼中帶引號的字面值("#RRGGBB" / '#RRGGBB'),註解與說明文字不算。
    """
    literal = re.compile(r"""["'](#[0-9A-Fa-f]{6})["']""")
    findings = []
    for relpath in HEX_LITERAL_FREE_MODULES:
        inside = False
        lines = (REPO_ROOT / relpath).read_text(encoding="utf-8").splitlines()
        for lineno, line in enumerate(lines, 1):
            if "BEGIN GENERATED:" in line:
                inside = True
            elif "END GENERATED:" in line:
                inside = False
            elif not inside and not line.lstrip().startswith("#"):
                for m in literal.finditer(line):
                    findings.append((relpath, lineno, m.group(1)))
    return findings


# ============== 檢查邏輯 ==============

def file_contains_any(path: Path, keywords: list[str]) -> bool:
    """檔案是否包含任一關鍵字"""
    if not path.exists():
        return False
    try:
        content = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, IsADirectoryError):
        return False
    return any(kw in content for kw in keywords)


def file_contains_all(path: Path, keywords: list[str]) -> bool:
    """檔案是否包含全部關鍵字（值級一致性檢查用）"""
    if not path.exists():
        return False
    try:
        content = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, IsADirectoryError):
        return False
    return all(kw in content for kw in keywords)


def check_concept_coverage(check: Check) -> tuple[bool, list[str], list[str]]:
    """檢查單一概念在預期檔案中的覆蓋情況。回傳 (是否全部通過, 缺漏的檔案, 在 optional 中發現的檔案)"""
    missing = []
    optional_found = []
    contains = file_contains_all if check.match_all else file_contains_any

    for relpath in check.expected_in:
        path = REPO_ROOT / relpath
        if not contains(path, check.keywords):
            missing.append(relpath)

    for relpath in check.optional_in:
        path = REPO_ROOT / relpath
        if file_contains_any(path, check.keywords):
            optional_found.append(relpath)

    return len(missing) == 0, missing, optional_found


def check_deprecated_terms() -> list[tuple[str, str, list[str]]]:
    """掃描整個 repo 找過時用詞。回傳 [(term, reason, found_in_files)]"""
    findings = []
    for entry in DEPRECATED_TERMS:
        term = entry["term"]
        found_in = []
        # 掃描所有 md / html / py / css 檔案(排除 .git、本檔案、CHANGELOG)
        # CHANGELOG.md 內保留歷史條目作為演進記錄,故排除
        for ext in ("md", "html", "py", "css"):
            for path in REPO_ROOT.rglob(f"*.{ext}"):
                if ".git" in path.parts:
                    continue
                if path.name == "check_drift.py":
                    continue
                # 歷史紀錄與遷移文件可保留 deprecated terms 作說明
                if path.name in ("CHANGELOG.md", "CONTRIBUTING.md"):
                    continue
                # docs/rfcs/ 內 RFC 文件可保留(描述演進過程)
                if "rfcs" in path.parts:
                    continue
                try:
                    if term in path.read_text(encoding="utf-8"):
                        found_in.append(str(path.relative_to(REPO_ROOT)))
                except (UnicodeDecodeError, IsADirectoryError):
                    continue
        if found_in:
            findings.append((term, entry["reason"], found_in))
    return findings


# ============== 主流程 ==============

def main():
    print("=" * 60)
    print("檢查跨檔案規範一致性")
    print("=" * 60)
    print()

    total_checks = len(CHECKS)
    passed_checks = 0
    failed_details = []

    # === 概念覆蓋檢查 ===
    print(f"【概念覆蓋檢查】共 {total_checks} 項")
    print()
    for check in CHECKS:
        ok, missing, optional_found = check_concept_coverage(check)
        status = "✓" if ok else "✗"
        print(f"  {status} {check.name}")
        if not ok:
            print(f"      預期出現但缺漏：")
            for m in missing:
                print(f"        - {m}")
            failed_details.append(check)
        else:
            passed_checks += 1
        if optional_found:
            print(f"      （選擇性出現於：{', '.join(optional_found)}）")

    print()
    print(f"  通過 {passed_checks}/{total_checks}")
    print()

    # === Pilot 規範清單(RFC 試行階段) ===
    drafts = report_draft_references()
    if drafts:
        print("【Pilot 試行中的規範】")
        print()
        print(f"  以下 {len(drafts)} 個 reference 為 status: draft,SKILL.md decision tree 未更新")
        print("  AI agent 不主動套用。詳見 docs/rfcs/")
        print()
        for path, rfc in drafts:
            print(f"  ● {path}")
            print(f"      RFC: {rfc}")
        print()

    # === 過時用詞檢查 ===
    print("【過時用詞檢查】")
    print()
    deprecated_findings = check_deprecated_terms()
    if not deprecated_findings:
        print("  ✓ 沒有過時用詞殘留")
        print()
    else:
        print(f"  ✗ 發現 {len(deprecated_findings)} 個過時用詞殘留：")
        print()
        for term, reason, files in deprecated_findings:
            print(f"  • 「{term}」")
            print(f"      原因：{reason}")
            for f in files:
                print(f"      殘留於：{f}")
            print()

    # === 生成檔同步檢查 ===
    print("【色票生成檔同步檢查】")
    print()
    token_errors, stale_files = check_generated_files()
    stray_hex = find_hex_outside_generated()
    generated_ok = not token_errors and not stale_files and not stray_hex
    if generated_ok:
        print("  ✓ 色票交付檔與 tokens/palette.json 一致")
        print("  ✓ 色票模組的 GENERATED 區塊外沒有 HEX 字面值")
    else:
        for e in token_errors:
            print(f"  ✗ tokens/palette.json:{e}")
        for relpath in stale_files:
            print(f"  ✗ 與 tokens/palette.json 不一致:{relpath}")
        if token_errors or stale_files:
            print("      修正:python3 dev-tools/build_tokens.py"
                  "(詳細差異:加 --check)")
        for relpath, lineno, value in stray_hex:
            print(f"  ✗ GENERATED 區塊外的 HEX 字面值:{relpath}:{lineno}  {value}")
        if stray_hex:
            print("      修正:改為引用區塊內的常數"
                  '(Python:NEUTRAL["300"];R:EPI_NEUTRAL[["300"]])')
    print()

    # === 文件數字檢查 ===
    print("【文件數字檢查】(以實際值比對文件中的宣稱)")
    print()
    counts_ok = True
    for r in check_documented_counts():
        if r["found"] == 0:
            counts_ok = False
            print(f"  ✗ {r['label']}:實際 {r['actual']},但沒有任何文件比對到 "
                  "── COUNT_CLAIMS 的 pattern 可能已失效")
        elif r["mismatches"]:
            counts_ok = False
            print(f"  ✗ {r['label']}:實際 {r['actual']},以下 "
                  f"{len(r['mismatches'])} 處不符:")
            for relpath, lineno, text in r["mismatches"]:
                print(f"        - {relpath}:{lineno}  「{text}」")
        else:
            print(f"  ✓ {r['label']}:實際 {r['actual']},"
                  f"文件中 {r['found']} 處皆相符")
    print()

    # === 版本號同步檢查 ===
    print("【版本號同步檢查】(以 CHANGELOG 最新已發布版本為準)")
    print()
    latest_version, version_problems = check_version_sync()
    if not version_problems:
        print(f"  ✓ 版本 {latest_version}:{len(VERSION_CLAIMS)} 處皆相符")
    else:
        for p in version_problems:
            print(f"  ✗ {p}")
    print()

    # === 總結 ===
    print("=" * 60)
    all_passed = ((passed_checks == total_checks) and (not deprecated_findings)
                  and generated_ok and counts_ok and not version_problems)
    if all_passed:
        print("✓ 所有檢查通過")
        print("=" * 60)
        return 0
    else:
        print("✗ 有檢查項目失敗,請依上方提示更新對應檔案")
        print()
        print("提示：")
        print("  - 若新增規範:在 CHECKS 列表中加入對應的 Check 項目")
        print("  - 若取代用詞:在 DEPRECATED_TERMS 中加入舊用詞")
        print("  - 若色票生成檔不一致:跑 python3 dev-tools/build_tokens.py")
        print("  - 若版本號不符:發版時把上列各處改成 CHANGELOG 的最新版本")
        print("  - 若文件數字不符:把上列各處改成實際值(不要改計數邏輯來遷就文件)")
        print("  - 修改完檔案後,重跑本腳本確認")
        print("=" * 60)
        return 1


if __name__ == "__main__":
    sys.exit(main())
