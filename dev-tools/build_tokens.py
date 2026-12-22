"""
build_tokens.py — 從 tokens/palette.json 生成所有色票交付檔

tokens/palette.json 是色票的唯一權威源（single source of truth）。
本腳本把它展開成各工具需要的格式，取代過去的人工同步與 `cp`。

執行方式（從 repo 根目錄；僅用標準函式庫，Python >= 3.8）：
    python3 dev-tools/build_tokens.py           # 生成／覆寫所有交付檔
    python3 dev-tools/build_tokens.py --check   # 只比對，不寫檔；有差異則 exit 1（CI 用）

生成目標分兩種：

1. 整檔生成（檔案內容完全由本腳本決定，請勿手改）
     resources/palette.csv            skill/epidemic-dataviz-palette.csv
     resources/powerbi-theme.json     skill/epidemic-dataviz-theme.json

2. 區塊生成（只替換 `BEGIN GENERATED: <名稱>` 與 `END GENERATED: <名稱>`
   兩行標記之間的內容；標記以外的函式、註解維持手寫）
     skill/scripts/epidemic_palette.py    區塊 palette
     skill/scripts/epidemic_palette.R     區塊 palette
     resources/quarto/_brand.yml          區塊 palette
     resources/quarto/epidemic.scss       區塊 defaults、rules
     resources/streamlit/config.toml      區塊 theme

生成結果不含時間戳，同一份 token 永遠產生相同的位元組，因此 --check 可重現。

要調整「版面」（哪個交付檔用哪個 token、區塊內的註解、Power BI 的字型設定）
→ 改本檔的 render_* 函式或樣板；要調整「色值、名稱、用途說明」→ 改 tokens/palette.json。
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
TOKENS_PATH = REPO_ROOT / "tokens" / "palette.json"

STEPS = ["50", "100", "200", "300", "400", "500", "600", "700", "800", "900"]
HEX_RE = re.compile(r"^#[0-9A-F]{6}$")


# ============== 讀取與驗證 ==============

def load_tokens(path: Path = TOKENS_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _hex(entry) -> str:
    """token 項目可以是 HEX 字串，或帶 name/usage 等欄位的 dict。"""
    return entry["hex"] if isinstance(entry, dict) else entry


def _all_hex(node, path=""):
    """走訪整棵 token 樹，產出 (路徑, 值) —— 只取看起來是色值的字串。"""
    if isinstance(node, dict):
        for k, v in node.items():
            if k.startswith("_") or k in ("name", "usage", "note", "description",
                                          "key", "csv_code"):
                continue
            yield from _all_hex(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _all_hex(v, f"{path}.{i}")
    elif isinstance(node, str) and node.startswith("#"):
        yield path, node


def validate(t: dict) -> list[str]:
    """token 檔內部一致性。回傳錯誤訊息列表（空 = 通過）。

    同一個色值會以不同角色出現在多個群組（例如主色同時是 primary.base、
    primary_scale.500、categorical[0]）。這裡確保它們改動時不會只改到一處。
    """
    errors = []

    for path, value in _all_hex(t):
        if not HEX_RE.match(value):
            errors.append(f"{path}: {value!r} 不是大寫 6 碼 HEX（#RRGGBB）")

    def same(a_label, a, b_label, b):
        if a != b:
            errors.append(f"{a_label}（{a}）必須等於 {b_label}（{b}）")

    for group in ("primary_scale", "neutral"):
        if list(t[group].keys()) != STEPS:
            errors.append(f"{group} 的級別必須依序為 {', '.join(STEPS)}")
    if list(t["scale_step_usage"].keys()) != STEPS:
        errors.append("scale_step_usage 的級別必須依序為 50…900")

    scale = {k: _hex(v) for k, v in t["primary_scale"].items()}
    same("primary.base", t["primary"]["base"], "primary_scale.500", scale.get("500"))
    same("primary.light", t["primary"]["light"], "primary_scale.300", scale.get("300"))
    same("primary.dark", t["primary"]["dark"], "primary_scale.600", scale.get("600"))
    same("primary.darker", t["primary"]["darker"], "primary_scale.800", scale.get("800"))

    cats = t["categorical"]
    if not cats or cats[0]["key"] != "sage":
        errors.append("categorical 第一項必須是 sage（主色）")
    else:
        same("categorical[0]", cats[0]["hex"], "primary.base", t["primary"]["base"])
    other_keys = [c["key"] for c in cats[1:]]
    if other_keys != list(t["categorical_scales"].keys()):
        errors.append(
            "categorical_scales 的鍵與順序必須對應 categorical 第 2 項之後："
            f"{other_keys}"
        )
    for c in cats[1:]:
        steps = t["categorical_scales"].get(c["key"], {})
        if list(steps.keys()) != STEPS:
            errors.append(f"categorical_scales.{c['key']} 的級別必須依序為 50…900")
        else:
            same(f"categorical_scales.{c['key']}.500", steps["500"],
                 f"categorical[{c['key']}]", c["hex"])

    for key, entry in t["monochrome"].items():
        expected = int(key.rsplit("_", 1)[1])
        if len(entry["colors"]) != expected:
            errors.append(f"monochrome.{key} 應有 {expected} 色，實際 {len(entry['colors'])}")

    return errors


def lookup(t: dict, ref: str) -> str:
    """以點號路徑取色值，例如 primary.base、neutral.900、categorical.1、diverging.3。"""
    node = t
    for part in ref.split("."):
        node = node[int(part)] if isinstance(node, list) else node[part]
    value = _hex(node)
    if not isinstance(value, str):
        raise KeyError(f"token 路徑 {ref!r} 不是單一色值")
    return value


def fill(template: str, t: dict) -> str:
    """把樣板中的 {{token.路徑}} 換成色值。"""
    return re.sub(r"\{\{([\w.]+)\}\}", lambda m: lookup(t, m.group(1)), template)


# ============== 排版小工具 ==============

def q(value: str) -> str:
    return f'"{value}"'


def rows_of(items: list[str], per_row: int) -> list[list[str]]:
    return [items[i:i + per_row] for i in range(0, len(items), per_row)]


def scale_hexes(t: dict, key: str) -> list[str]:
    return [t["categorical_scales"][key][s] for s in STEPS]


# ============== Python 模組區塊 ==============

def render_python_block(t: dict) -> str:
    p = t["primary"]
    out: list[str] = []
    add = out.append

    add("# === 主色階 ===")
    add(f'PRIMARY        = {q(p["base"])}')
    add(f'PRIMARY_LIGHT  = {q(p["light"])}')
    add(f'PRIMARY_DARK   = {q(p["dark"])}   # 折線主序列')
    add(f'PRIMARY_DARKER = {q(p["darker"])}   # 重點均線、深色標題')
    add("")
    add("PRIMARY_SCALE = [")
    for row in rows_of([q(_hex(v)) for v in t["primary_scale"].values()], 5):
        add("    " + ", ".join(row) + ",")
    add("]")
    add("")

    add("# === 單色預設組合 ===")
    add("# 用於「顏色不傳達類別差異」的情境(序數、時序、層次比較)")
    add("# 比類別配色更克制,讀者把注意力放在資料形狀而非色塊區分")
    add("")
    add("MONOCHROME = {")
    mono = list(t["monochrome"].items())
    for i, (key, entry) in enumerate(mono):
        for line in entry.get("description", []):
            add(f"    # {line}")
        head = f'    "{key}": ['
        colors = [q(c) for c in entry["colors"]]
        if len(colors) <= 5:
            add(head + ", ".join(colors) + "],")
        else:  # 超過 5 色折成兩行，續行對齊第一個色值
            first, rest = colors[:4], colors[4:]
            add(head + ", ".join(first) + ",")
            add(" " * len(head) + ", ".join(rest) + "],")
        if i < len(mono) - 1:
            add("")
    add("}")
    add("")

    add("# === 類別配色（依優先順序：綠 → 藍 → 黃 → 鴨綠 → 銅 → 梅）===")
    add("CATEGORICAL = [")
    for c in t["categorical"]:
        note = f'（{c["note"]}）' if c.get("note") else ""
        add(f'    {q(c["hex"])},  # {c["name"]}{note}')
    add("]")
    add("")

    add("# === 類別色完整 10 級色階(對應 PRIMARY_SCALE 結構)===")
    add("# 500 = CATEGORICAL 主色(權威);其他級別由 dev-tools/generate_categorical_scales.py 生成")
    add("# 淺階(50-400)用 PRIMARY 該級 lightness + 部分類別色加 hue shift 拉開視覺")
    add("# 深階(600-900)用該類別 base lightness × PRIMARY 比例")
    add("# 50/100 level lightness 比 PRIMARY 對應級低(0.93/0.88 vs 0.97/0.92),")
    add("# 讓非主色 hue 有更多色感空間")
    add("")
    scale_keys = list(t["categorical_scales"].keys())
    for key in scale_keys:
        add(f"{key.upper()}_SCALE = [")
        for step in STEPS:
            mark = " ← base" if step == "500" else ""
            add(f'    {q(t["categorical_scales"][key][step])},  # {step}{mark}')
        add("]")
        add("")

    add("# 統一 lookup:類別名 → 色階(便於迴圈處理或多序列 emphasis)")
    add("CATEGORICAL_SCALES = {")
    names = [("sage", "PRIMARY_SCALE")] + [(k, f"{k.upper()}_SCALE") for k in scale_keys]
    width = max(len(k) for k, _ in names) + 3
    for key, const in names:
        add(f'    {(q(key) + ":").ljust(width)} {const},')
    add("}")
    add("")

    def py_dict(name: str, group: dict) -> None:
        add(f"{name} = {{")
        w = max(len(k) for k in group) + 3
        for key, entry in group.items():
            note = f'  # {entry["note"]}' if isinstance(entry, dict) and entry.get("note") else ""
            add(f'    {(q(key) + ":").ljust(w)} {q(_hex(entry))},{note}')
        add("}")
        add("")

    add("# 折線專用加深版")
    py_dict("LINE_COLORS", t["line"])
    add("# === 強調色家族（紅／橙系，僅用於警示）===")
    py_dict("ACCENT", t["accent"])

    add("# === 中性色 ===")
    add("NEUTRAL = {")
    cells = [f'{(q(k) + ":").ljust(6)} {q(_hex(v))}' for k, v in t["neutral"].items()]
    for row in rows_of(cells, 3):
        add("    " + ", ".join(row) + ",")
    add("}")
    add("")

    add("# === 語意色 ===")
    py_dict("SEMANTIC", t["semantic"])

    add("# === 序列色階（單向）===")
    add("SEQUENTIAL = [")
    for row in rows_of([q(c) for c in t["sequential"]], 4):
        add("    " + ", ".join(row) + ",")
    add("]")
    add("")

    add("# === 發散色階（雙向：負 ← 中 → 正）===")
    add("DIVERGING = [")
    for row in _diverging_rows(t):
        add("    " + ", ".join(row) + ",")
    add("]")
    return "\n".join(out) + "\n"


def _diverging_rows(t: dict) -> list[list[str]]:
    """發散色階排成「負側 / 中點 / 正側」三行，中點獨立一行。"""
    d = [q(c) for c in t["diverging"]]
    mid = len(d) // 2
    return [d[:mid], [d[mid]], d[mid + 1:]]


# ============== R 模組區塊 ==============

def render_r_block(t: dict) -> str:
    p = t["primary"]
    out: list[str] = []
    add = out.append

    def r_vector(name: str, rows: list[list[str]]) -> None:
        add(f"{name} <- c(")
        for i, row in enumerate(rows):
            add("  " + ", ".join(row) + ("," if i < len(rows) - 1 else ""))
        add(")")

    def r_list(name: str, group: dict) -> None:
        add(f"{name} <- list(")
        w = max(len(k) for k in group)
        items = list(group.items())
        for i, (key, entry) in enumerate(items):
            last = i == len(items) - 1
            note = entry.get("note") if isinstance(entry, dict) else None
            line = f"  {key.ljust(w)} = {q(_hex(entry))}" + ("" if last else ",")
            add(line + (f"  # {note}" if note else ""))
        add(")")

    add("# === 主色階 ===")
    add(f'EPI_PRIMARY        <- {q(p["base"])}')
    add(f'EPI_PRIMARY_LIGHT  <- {q(p["light"])}')
    add(f'EPI_PRIMARY_DARK   <- {q(p["dark"])}   # 折線主序列')
    add(f'EPI_PRIMARY_DARKER <- {q(p["darker"])}   # 重點均線、深色標題')
    add("")
    r_vector("EPI_PRIMARY_SCALE",
             rows_of([q(_hex(v)) for v in t["primary_scale"].values()], 5))
    add("")

    add("# === 類別配色（依優先順序：綠 → 藍 → 黃 → 鴨綠 → 銅 → 梅）===")
    add("# 取用時依序取所需數量（2 類別取前 2，不可跳號）。最多 6 類別，")
    add(f'# 超過請合併為「其他」（中性灰 {lookup(t, "neutral.300")}）。')
    add("EPI_CATEGORICAL <- c(")
    cats = t["categorical"]
    for i, c in enumerate(cats):
        note = f'（{c["note"]}）' if c.get("note") else ""
        sep = ",  " if i < len(cats) - 1 else "   "
        add(f'  {q(c["hex"])}{sep}# {c["name"]}{note}')
    add(")")
    add("")

    add("# === 類別色完整 10 級色階(對應 EPI_PRIMARY_SCALE 結構)===")
    add("# 500 = EPI_CATEGORICAL 主色;其他級別由 dev-tools/generate_categorical_scales.py 生成")
    scale_keys = list(t["categorical_scales"].keys())
    for key in scale_keys:
        h = [q(c) for c in scale_hexes(t, key)]
        add(f"EPI_{key.upper()}_SCALE <- c(")
        add("  " + ", ".join(h[:5]) + ",")
        add(f"  {h[5]},  # 500 ← base")
        add("  " + ", ".join(h[6:]))
        add(")")
    add("")

    add("# 統一 lookup list")
    add("EPI_CATEGORICAL_SCALES <- list(")
    names = [("sage", "EPI_PRIMARY_SCALE")] + [
        (k, f"EPI_{k.upper()}_SCALE") for k in scale_keys]
    w = max(len(k) for k, _ in names)
    for i, (key, const) in enumerate(names):
        add(f"  {key.ljust(w)} = {const}" + ("," if i < len(names) - 1 else ""))
    add(")")
    add("")

    add("# === 折線專用加深版（細線比色塊顯淺，需加深以維持對比）===")
    r_list("EPI_LINE_COLORS", t["line"])
    add("")

    add("# === 單色預設組合（Pattern E：顏色不傳達類別差異時）===")
    add("# 用於序數、時序、層次比較。淺 → 深須對應 弱 → 強 / 過去 → 現在。")
    add("EPI_MONOCHROME <- list(")
    mono = list(t["monochrome"].items())
    for i, (key, entry) in enumerate(mono):
        tail = "," if i < len(mono) - 1 else ""
        head = f"  {key} = c("
        colors = [q(c) for c in entry["colors"]]
        if len(colors) <= 6:
            add(head + ", ".join(colors) + ")" + tail)
        else:
            add(head + ", ".join(colors[:4]) + ",")
            add(" " * len(head) + ", ".join(colors[4:]) + ")" + tail)
    add(")")
    add("")

    add("# === 強調色家族（紅／橙系，僅用於警示，不可作一般類別色）===")
    r_list("EPI_ACCENT", t["accent"])
    add("")

    add("# === 中性色 ===")
    add("EPI_NEUTRAL <- list(")
    cells = [f"{q(k).ljust(5)} = {q(_hex(v))}" for k, v in t["neutral"].items()]
    n_rows = rows_of(cells, 3)
    for i, row in enumerate(n_rows):
        add("  " + ", ".join(row) + ("," if i < len(n_rows) - 1 else ""))
    add(")")
    add("")

    add("# === 語意色（KPI / 狀態）===")
    r_list("EPI_SEMANTIC", t["semantic"])
    add("")

    add("# === 序列色階（單向：低 → 高）===")
    r_vector("EPI_SEQUENTIAL", rows_of([q(c) for c in t["sequential"]], 4))
    add("")

    mid = t["diverging"][len(t["diverging"]) // 2]
    add(f"# === 發散色階（雙向：負 ← 中 → 正）。中點 {mid} 非純白，避免零值看似缺資料 ===")
    r_vector("EPI_DIVERGING", _diverging_rows(t))
    return "\n".join(out) + "\n"


# ============== palette.csv（整檔）==============

def _rgb(hex_value: str) -> tuple[int, int, int]:
    return tuple(int(hex_value[i:i + 2], 16) for i in (1, 3, 5))


def render_csv(t: dict) -> str:
    rows: list[tuple[str, str, str, str, str]] = []  # Group, Name, Code, HEX, Usage

    for step, e in t["primary_scale"].items():
        rows.append(("Primary Scale", e["name"], f"p-{step}", e["hex"], e["usage"]))
    for i, c in enumerate(t["categorical"], 1):
        rows.append(("Categorical", c["name"], f"cat-{i}", c["hex"], c["usage"]))
    for key, e in t["accent"].items():
        rows.append(("Accent", e["name"], key, e["hex"], e["usage"]))
    for step, e in t["neutral"].items():
        rows.append(("Neutral", f"Neutral {step}", f"n-{step}", e["hex"], e["usage"]))
    for key, e in t["semantic"].items():
        rows.append(("Semantic", e["name"], key, e["hex"], e["usage"]))
    for e in t["line"].values():
        if e.get("csv_code"):  # 只有與類別色不同的折線加深版列入 CSV
            rows.append(("Line Variants", e["name"], e["csv_code"], e["hex"], e["usage"]))
    for key, steps in t["categorical_scales"].items():
        label = key.capitalize()
        for step in STEPS:
            rows.append((f"{label} Scale", f"{label} {step}", f"{key}-{step}",
                         steps[step], t["scale_step_usage"][step]))

    lines = ["Group,Name,Code,HEX,R,G,B,Usage"]
    for group, name, code, hex_value, usage in rows:
        for field in (group, name, code, usage):
            if any(ch in field for ch in ',"\n'):
                raise ValueError(f"palette.csv 欄位不可含逗號、引號或換行：{field!r}")
        r, g, b = _rgb(hex_value)
        lines.append(f"{group},{name},{code},{hex_value},{r},{g},{b},{usage}")
    return "\n".join(lines) + "\n"


# ============== 樣板（整檔或區塊）==============

POWERBI_TEMPLATE = """\
{
  "name": "Epidemic Data Viz Theme",
  "dataColors": [
    "{{categorical.0}}",
    "{{categorical.1}}",
    "{{categorical.2}}",
    "{{categorical.3}}",
    "{{categorical.4}}",
    "{{categorical.5}}",
    "{{accent.terracotta}}",
    "{{accent.clay}}"
  ],
  "background": "{{base.white}}",
  "foreground": "{{neutral.900}}",
  "tableAccent": "{{primary.base}}",
  "good": "{{semantic.success}}",
  "neutral": "{{neutral.400}}",
  "bad": "{{semantic.danger}}",
  "maximum": "{{primary.darker}}",
  "center": "{{diverging.3}}",
  "minimum": "{{diverging.6}}",
  "null": "{{neutral.300}}",
  "visualStyles": {
    "*": {
      "*": {
        "*": [
          {
            "fontFamily": "Segoe UI",
            "fontSize": 11
          }
        ],
        "title": [
          {
            "fontFamily": "Segoe UI Semibold",
            "fontSize": 14,
            "fontColor": { "solid": { "color": "{{neutral.900}}" } }
          }
        ]
      }
    }
  }
}
"""

BRAND_YML_PALETTE = """\
    sage:        "{{primary.base}}"   # 主色 500
    sage-dark:   "{{primary.dark}}"   # 主色 600（折線、連結）
    sage-darker: "{{primary.darker}}"   # 主色 800（標題、重點均線）
    slate-blue:  "{{categorical.1}}"   # 類別 02
    mustard:     "{{categorical.2}}"   # 類別 03
    teal:        "{{categorical.3}}"   # 類別 04
    bronze:      "{{categorical.4}}"   # 類別 05
    plum:        "{{categorical.5}}"   # 類別 06
    alert:       "{{accent.alert}}"   # 警示紅（僅強調）
    caution:     "{{accent.caution}}"   # 注意提醒
    success:     "{{semantic.success}}"
    info:        "{{semantic.info}}"
    neutral-900: "{{neutral.900}}"
    neutral-700: "{{neutral.700}}"
    neutral-300: "{{neutral.300}}"
    neutral-100: "{{neutral.100}}"
    white:       "{{base.white}}"
"""

SCSS_DEFAULTS = """\
// 主色與語意色（Bootstrap 變數）
$primary:   {{primary.base}} !default;
$secondary: {{categorical.1}} !default;
$success:   {{semantic.success}} !default;
$info:      {{semantic.info}} !default;
$warning:   {{semantic.warning}} !default;
$danger:    {{semantic.danger}} !default;

// 文字 / 背景 / 連結
$body-color:     {{neutral.700}} !default;   // Neutral 700
$body-bg:        {{base.white}} !default;
$link-color:     {{primary.dark}} !default;   // 主色 600（對白底過 AA）
$headings-color: {{primary.darker}} !default;   // 主色 800
"""

SCSS_RULES = """\
// 類別配色 CSS 變數，供自訂圖表 / 表格 / Observable 使用
:root {
  --epi-cat-1: {{categorical.0}};
  --epi-cat-2: {{categorical.1}};
  --epi-cat-3: {{categorical.2}};
  --epi-cat-4: {{categorical.3}};
  --epi-cat-5: {{categorical.4}};
  --epi-cat-6: {{categorical.5}};
  --epi-alert:        {{accent.alert}};
  --epi-line-primary: {{line.primary}};
  --epi-line-mustard: {{line.yellow}};
}

// callout 主色化
.callout.callout-style-default > .callout-header {
  background-color: {{primary_scale.50}};
}
"""

STREAMLIT_THEME = """\
[theme]
primaryColor = "{{primary.base}}"             # Sage 主色：互動元件、滑桿、選取、連結
backgroundColor = "{{base.white}}"          # 主背景
secondaryBackgroundColor = "{{neutral.100}}" # 側欄／卡片背景（Neutral 100）
textColor = "{{neutral.900}}"                # 內文（Neutral 900）
font = "sans serif"
"""


# ============== 區塊替換 ==============

def replace_block(text: str, name: str, body: str, relpath: str) -> str:
    """替換 `BEGIN GENERATED: name` 與 `END GENERATED: name` 兩行之間的內容。

    標記行本身（含其註解符號與說明文字）保留不動。
    """
    lines = text.split("\n")
    begin_re = re.compile(rf"BEGIN GENERATED: {re.escape(name)}(\s|$)")
    end_re = re.compile(rf"END GENERATED: {re.escape(name)}(\s|$)")
    begins = [i for i, line in enumerate(lines) if begin_re.search(line)]
    ends = [i for i, line in enumerate(lines) if end_re.search(line)]
    if len(begins) != 1 or len(ends) != 1 or ends[0] <= begins[0]:
        raise ValueError(
            f"{relpath}: 找不到成對的 GENERATED 標記「{name}」"
            f"（BEGIN {len(begins)} 個、END {len(ends)} 個）"
        )
    new_lines = lines[:begins[0] + 1] + body.rstrip("\n").split("\n") + lines[ends[0]:]
    return "\n".join(new_lines)


# ============== 目標清單 ==============

def build_all(t: dict) -> dict[str, str]:
    """回傳 {相對路徑: 應有的完整檔案內容}。"""
    csv_text = render_csv(t)
    powerbi_text = fill(POWERBI_TEMPLATE, t)
    json.loads(powerbi_text)  # 樣板填值後必須仍是合法 JSON

    outputs = {
        "resources/palette.csv": csv_text,
        "skill/epidemic-dataviz-palette.csv": csv_text,
        "resources/powerbi-theme.json": powerbi_text,
        "skill/epidemic-dataviz-theme.json": powerbi_text,
    }

    block_targets = [
        ("skill/scripts/epidemic_palette.py", [("palette", render_python_block(t))]),
        ("skill/scripts/epidemic_palette.R", [("palette", render_r_block(t))]),
        ("resources/quarto/_brand.yml", [("palette", fill(BRAND_YML_PALETTE, t))]),
        ("resources/quarto/epidemic.scss", [("defaults", fill(SCSS_DEFAULTS, t)),
                                            ("rules", fill(SCSS_RULES, t))]),
        ("resources/streamlit/config.toml", [("theme", fill(STREAMLIT_THEME, t))]),
    ]
    for relpath, blocks in block_targets:
        text = (REPO_ROOT / relpath).read_text(encoding="utf-8")
        for name, body in blocks:
            text = replace_block(text, name, body, relpath)
        outputs[relpath] = text
    return outputs


def find_stale(outputs: dict[str, str]) -> dict[str, str]:
    """回傳 {相對路徑: unified diff}，只含與磁碟內容不一致的檔案。"""
    stale = {}
    for relpath, expected in outputs.items():
        path = REPO_ROOT / relpath
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if current != expected:
            stale[relpath] = "".join(difflib.unified_diff(
                current.splitlines(keepends=True),
                expected.splitlines(keepends=True),
                fromfile=f"{relpath}（已提交）",
                tofile=f"{relpath}（由 tokens 生成）",
            ))
    return stale


def check() -> tuple[list[str], dict[str, str]]:
    """供 check_drift.py 呼叫：回傳 (token 驗證錯誤, 過期檔案的 diff)。"""
    t = load_tokens()
    errors = validate(t)
    if errors:
        return errors, {}
    return [], find_stale(build_all(t))


# ============== 主流程 ==============

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="從 tokens/palette.json 生成色票交付檔")
    parser.add_argument("--check", action="store_true",
                        help="只比對不寫檔；生成結果與已提交檔案不一致時 exit 1")
    args = parser.parse_args(argv)

    t = load_tokens()
    errors = validate(t)
    if errors:
        print("✗ tokens/palette.json 驗證失敗：")
        for e in errors:
            print(f"  - {e}")
        return 1

    outputs = build_all(t)
    stale = find_stale(outputs)

    if args.check:
        if not stale:
            print(f"✓ {len(outputs)} 個生成檔與 tokens/palette.json 一致")
            return 0
        print(f"✗ {len(stale)} 個檔案與 tokens/palette.json 不一致：")
        for relpath, diff in stale.items():
            print(f"\n── {relpath} ──")
            print(diff, end="")
        print("\n修正方式：python3 dev-tools/build_tokens.py（色值請改 tokens/palette.json，"
              "不要直接改生成檔）")
        return 1

    for relpath, expected in outputs.items():
        if relpath in stale:
            (REPO_ROOT / relpath).write_text(expected, encoding="utf-8")
            print(f"  ✎ 已更新 {relpath}")
        else:
            print(f"  ✓ 無變動 {relpath}")
    print(f"\n完成：{len(stale)} 個更新、{len(outputs) - len(stale)} 個無變動。"
          "接著請跑 python3 skill/tests/test_palette.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
