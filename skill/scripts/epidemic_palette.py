"""
epidemic_palette.py
疫情資料視覺化指引共用色票模組

匯入方式：
    from epidemic_palette import PRIMARY, CATEGORICAL, apply_style
    apply_style()
"""
import matplotlib.pyplot as plt
from matplotlib import font_manager
import os

# BEGIN GENERATED: palette — 由 dev-tools/build_tokens.py 依 tokens/palette.json 生成,請勿手改此區塊
# === 主色階 ===
PRIMARY        = "#739A6D"
PRIMARY_LIGHT  = "#B4C9B1"
PRIMARY_DARK   = "#5D7F58"   # 折線主序列
PRIMARY_DARKER = "#374C34"   # 重點均線、深色標題

PRIMARY_SCALE = [
    "#F6F9F6", "#E8EEE7", "#D1DECF", "#B4C9B1", "#91B08C",
    "#739A6D", "#5D7F58", "#496345", "#374C34", "#253423",
]

# === 單色預設組合 ===
# 用於「顏色不傳達類別差異」的情境(序數、時序、層次比較)
# 比類別配色更克制,讀者把注意力放在資料形狀而非色塊區分

MONOCHROME = {
    # 2 序列：本機關 vs 其他/平均（深色 + 淺中性灰）
    # 對比 ≥ 2.0,焦點與對照清楚可分
    "focus_2": ["#496345", "#CACFC9"],

    # 3 序列：低/中/高，或 過去/現在/未來 (淺→深)
    "scale_3": ["#B4C9B1", "#739A6D", "#374C34"],

    # 4 序列：序數類別,如 第1/2/3/4季,輕/中/重/極重症 (淺→深)
    "scale_4": ["#D1DECF", "#91B08C", "#5D7F58", "#374C34"],

    # 5 序列：細緻層次,如 5 個年齡層,5 個區間 (淺→深)
    "scale_5": ["#D1DECF", "#B4C9B1", "#91B08C", "#5D7F58", "#374C34"],

    # 6 序列：完整年齡帶,6 個月份,等等 (淺→深)
    "scale_6": ["#E8EEE7", "#D1DECF", "#B4C9B1", "#91B08C",
                "#5D7F58", "#374C34"],

    # 7 序列：一週、7 個年齡組,需要強化視覺間距 (淺→深)
    "scale_7": ["#E8EEE7", "#D1DECF", "#B4C9B1", "#91B08C",
                "#739A6D", "#5D7F58", "#374C34"],
}

# === 類別配色（依優先順序：綠 → 藍 → 黃 → 鴨綠 → 銅 → 梅）===
CATEGORICAL = [
    "#739A6D",  # 01 Sage（主色）
    "#587A9D",  # 02 Slate Blue
    "#C8A041",  # 03 Mustard
    "#49888D",  # 04 Teal
    "#916E46",  # 05 Bronze
    "#955F71",  # 06 Plum
]

# === 類別色完整 10 級色階(對應 PRIMARY_SCALE 結構)===
# 500 = CATEGORICAL 主色(權威);其他級別由 dev-tools/generate_categorical_scales.py 生成
# 淺階(50-400)用 PRIMARY 該級 lightness + 部分類別色加 hue shift 拉開視覺
# 深階(600-900)用該類別 base lightness × PRIMARY 比例
# 50/100 level lightness 比 PRIMARY 對應級低(0.93/0.88 vs 0.97/0.92),
# 讓非主色 hue 有更多色感空間

SLATE_SCALE = [
    "#EBEDF0",  # 50
    "#DBE0E6",  # 100
    "#CBD6E2",  # 200
    "#A8B9CD",  # 300
    "#7E97B7",  # 400
    "#587A9D",  # 500 ← base
    "#486480",  # 600
    "#394E64",  # 700
    "#2A3B4D",  # 800
    "#1C2835",  # 900
]

MUSTARD_SCALE = [
    "#F2F0E8",  # 50
    "#EBE6D6",  # 100
    "#EDE4C0",  # 200
    "#E1D299",  # 300
    "#D4BD68",  # 400
    "#C8A041",  # 500 ← base
    "#A88531",  # 600
    "#826727",  # 700
    "#654F1C",  # 800
    "#463612",  # 900
]

TEAL_SCALE = [
    "#EAF0F0",  # 50
    "#DAE6E6",  # 100
    "#C9E2E4",  # 200
    "#A8CFD2",  # 300
    "#7FB9BD",  # 400
    "#49888D",  # 500 ← base
    "#3C6F73",  # 600
    "#2F575A",  # 700
    "#234345",  # 800
    "#172E2F",  # 900
]

BRONZE_SCALE = [
    "#F0EDEA",  # 50
    "#E7DFDA",  # 100
    "#E5D4C8",  # 200
    "#D4B9A6",  # 300
    "#C0987C",  # 400
    "#916E46",  # 500 ← base
    "#765A39",  # 600
    "#5C462D",  # 700
    "#473622",  # 800
    "#312416",  # 900
]

PLUM_SCALE = [
    "#EFEBEE",  # 50
    "#E5DCE2",  # 100
    "#E0CDDA",  # 200
    "#CCAEC0",  # 300
    "#B4889E",  # 400
    "#955F71",  # 500 ← base
    "#7A4E5C",  # 600
    "#5F3D48",  # 700
    "#492E37",  # 800
    "#321F25",  # 900
]

# 統一 lookup:類別名 → 色階(便於迴圈處理或多序列 emphasis)
CATEGORICAL_SCALES = {
    "sage":    PRIMARY_SCALE,
    "slate":   SLATE_SCALE,
    "mustard": MUSTARD_SCALE,
    "teal":    TEAL_SCALE,
    "bronze":  BRONZE_SCALE,
    "plum":    PLUM_SCALE,
}

# 折線專用加深版
LINE_COLORS = {
    "primary": "#5D7F58",
    "blue":    "#587A9D",
    "yellow":  "#A8821F",  # Mustard 加深
    "teal":    "#356B70",
}

# === 強調色家族（紅／橙系，僅用於警示）===
ACCENT = {
    "alert":      "#BE373C",
    "terracotta": "#B5584A",
    "clay":       "#B87B61",
    "caution":    "#D2962D",
}

# === 中性色 ===
NEUTRAL = {
    "50":  "#FAFAFA", "100": "#F2F3F1", "200": "#E4E7E4",
    "300": "#CACFC9", "400": "#A2ABA0", "500": "#7A8778",
    "600": "#5D675B", "700": "#444C43", "800": "#2C312B",
    "900": "#181B18",
}

# === 語意色 ===
SEMANTIC = {
    "success": "#54734F",
    "warning": "#D2962D",
    "danger":  "#BE373C",
    "info":    "#477A9E",
}

# === 序列色階（單向）===
SEQUENTIAL = [
    "#F1F5F0", "#D4E0D2", "#AEC5AB", "#8BAC86",
    "#6A9164", "#506D4B", "#354832",
]

# === 發散色階（雙向：負 ← 中 → 正）===
DIVERGING = [
    "#476043", "#71936C", "#B2BFB0",
    "#F2F3F2",
    "#D8C5C0", "#BC8776", "#965440",
]
# END GENERATED: palette


def _build_font_list(use_chinese):
    """偵測本機可用的 CJK 字型,構建按優先順序排列的字型 list。

    matplotlib 拿到 list 後會依序試;這裡先過濾本機可用字型,
    避免渲染時拋出 "Font family not found" warnings。

    若本機完全沒任何 CJK 字型,中文字會以方塊顯示。建議安裝:
      - macOS:  brew install --cask font-noto-sans-cjk
      - Linux:  sudo apt-get install fonts-noto-cjk
      - Windows: https://fonts.google.com/noto/specimen/Noto+Sans+TC
    """
    if not use_chinese:
        return ["DejaVu Sans"]

    candidates = [
        # 跨平台優先(若有安裝)
        "Noto Sans TC",
        "Noto Sans CJK TC",
        "Noto Sans CJK JP",
        "Source Han Sans TC",        # Adobe 思源黑體
        # macOS modern fonts(PingFang 在 matplotlib 註冊可能僅 HK variant)
        "PingFang TC",
        "PingFang HK",
        "PingFang SC",
        "Hiragino Sans",             # macOS 內建,日文為主但 CJK 涵蓋完整
        "Hiragino Sans GB",
        "Hiragino Maru Gothic Pro",  # 圓體 fallback(與主指引 sans-serif 略不同,後置)
        # macOS 舊字型 fallback(glyph 涵蓋率較低)
        "Heiti TC",
        "Heiti SC",
        "STHeiti",
        "LiHei Pro",                 # 舊版繁中
        # Windows 內建
        "Microsoft JhengHei",
        "Microsoft YaHei",
        "SimHei",
        # Linux 開源
        "WenQuanYi Micro Hei",
        "Noto Sans SC",
    ]
    available = {f.name for f in font_manager.fontManager.ttflist}
    matched = [c for c in candidates if c in available]
    # 結尾加非 CJK fallback,確保拉丁字符 / 數字 / 標點仍能正常渲染
    return matched + ["DejaVu Sans"]


def apply_style(use_chinese=True):
    """套用本指引的 matplotlib 全域樣式"""
    plt.rcParams.update({
        # 顏色
        "axes.prop_cycle": plt.cycler(color=CATEGORICAL),

        # 邊框：移除頂部右側
        "axes.spines.top":   False,
        "axes.spines.right": False,
        "axes.edgecolor":    NEUTRAL["300"],
        "axes.linewidth":    0.8,

        # 網格：預設僅水平線（直條/折線最常見的判讀方向）
        # 需要垂直格線時（如散佈圖、水平長條圖），個別圖表手動開啟
        "axes.grid":      True,
        "axes.grid.axis": "y",
        "axes.axisbelow": True,
        "grid.color":     NEUTRAL["200"],
        "grid.linewidth": 0.6,
        "grid.linestyle": "-",

        # 字體:CJK 自動 fallback。macOS/Windows/Linux 都能用,
        # 不需要強制使用者安裝特定字型(雖然推薦 Noto Sans TC)
        "font.family":      "sans-serif",
        "font.sans-serif":  _build_font_list(use_chinese),
        "font.size":        11,
        "axes.titlesize":   14,
        "axes.titleweight": "semibold",
        "axes.titlepad":  14,
        "axes.labelsize": 11,
        "axes.labelcolor": NEUTRAL["700"],
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "xtick.color":    NEUTRAL["600"],
        "ytick.color":    NEUTRAL["600"],
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "xtick.major.pad":  6,
        "ytick.major.pad":  6,

        # 圖例
        "legend.frameon":     False,
        "legend.fontsize":    10,
        "legend.title_fontsize": 11,

        # 輸出
        "figure.dpi":       100,
        "savefig.dpi":      150,
        "savefig.bbox":     "tight",
        "savefig.facecolor": "white",
        "figure.facecolor": "white",
    })


def trailing_ma(data, window=7, decimals=0):
    """Trailing 移動平均（本日含前 window-1 日,即 i-6 到 i)

    Args:
        data: 數值序列
        window: 窗口天數(預設 7)
        decimals: 四捨五入位數。預設 0 → 回傳整數(適用病例數等計數資料)。
                  **發生率、陽性率等小數資料請傳 1 或 2,或傳 None 不取整**,
                  否則小數值會被取整成 0/1 而失真。

    前 window-1 天因為窗口不足,使用自適應窗口(從第 1 天累積到當天)避免斷線。
    採用 trailing 而非 centered 因為:
      1. 通用慣例(WHO/CDC/JHU 等公開儀表板皆採 trailing)
      2. 即時 dashboard 場景無未來資料可用
      3. 不需要在不同情境切換不同 MA 演算法

    缺值(None 或 NaN):窗口內只要含缺值,該期回傳 NaN,不以較短窗口硬算、
    不以 0 代替(M3 資料完整性 modifier 規則 14)。畫成折線時線段會在該處斷開。
    """
    def _round(v):
        if decimals is None:
            return v
        return round(v) if decimals == 0 else round(v, decimals)

    n = len(data)
    out = []
    for i in range(n):
        win = data[max(0, i - window + 1):i + 1]
        if any(_is_missing(v) for v in win):
            out.append(float("nan"))
        else:
            out.append(_round(sum(win) / len(win)))
    return out


def _is_missing(v):
    """None 或 NaN 視為缺值"""
    return v is None or v != v


# === M3 資料完整性 modifier 輔助(Pilot,RFC 2026-12-01)===
# 規範見 references/M3-data-completeness.md。M3 為 opt-in:
# 僅在使用者要求或資料明確標示未完整 / 含缺值時使用。

def split_incomplete(values, k):
    """把序列切成 (完整段, 未完整段),不涉及繪圖

    Args:
        values: 任何可切片的序列(數值、日期皆可)
        k: 尾端未完整的期數。依疾病與通報管道由製圖者給定,本函式不設預設值

    Returns:
        (complete, incomplete) —— 即 (values[:-k], values[-k:]);k=0 時未完整段為空
    """
    n = len(values)
    if not isinstance(k, int) or isinstance(k, bool) or k < 0 or k > n:
        raise ValueError(f"k 必須是 0 到 {n} 之間的整數,收到 {k!r}")
    if k == 0:
        return values[:], values[:0]
    return values[:-k], values[-k:]


def mark_incomplete(ax, start, label=None, n=None, unit="日"):
    """在未完整區段的起點畫界線並加文字標註(M3 規則 5)

    只新增界線與文字,不改動既有圖形元素;直條 / 折線的樣式切換由呼叫端處理。

    Args:
        ax: matplotlib Axes
        start: 界線的 x 位置(日期或數值)。直條圖請傳兩根直條之間的位置,
               例如每日資料用 `dates[-k] - timedelta(hours=12)`
        label: 標註文字。省略時由 n 與 unit 組成標準句型
        n: 未完整期數,用於標準句型「近 N 日資料尚未完整」
        unit: 期別單位,「日」或「週」

    Returns:
        (line, text) —— 界線與標註的 artist

    標註必須說明範圍:label 與 n 至少要給一個,否則拋出 ValueError。
    """
    if label is None:
        if n is None:
            raise ValueError(
                "請提供 label 或 n:界線標註必須說明範圍(如「近 7 日資料尚未完整」)")
        label = f"近 {n} {unit}資料尚未完整"
    line = ax.axvline(start, color=NEUTRAL["500"], linewidth=1,
                      linestyle=(0, (4, 3)), zorder=3)
    # annotate 不會自動轉換日期單位,先轉成軸的數值座標
    text = ax.annotate(
        label, xy=(ax.convert_xunits(start), 0.98),
        xycoords=ax.get_xaxis_transform(),
        xytext=(6, 0), textcoords="offset points",
        ha="left", va="top", fontsize=9, color=NEUTRAL["700"],
        linespacing=1.35)
    return line, text


def hide_y_axis(ax):
    """當長條上已標註數值時，可隱藏 Y 軸減少視覺冗餘

    隱藏項目：Y 軸標籤文字、刻度、刻度線、Y 軸標題、水平格線
    （X 軸軸線保留，仍需區分長條與背景）

    Args:
        ax: matplotlib Axes 物件
    """
    ax.tick_params(axis="y", which="both", left=False, labelleft=False)
    ax.set_ylabel("")
    ax.spines["left"].set_visible(False)
    ax.grid(False)


# === 日期軸格式化輔助 ===
# 疫情資料的時間軸常見三種情境：短期（天/週）、中期（月）、跨年
# 以下函式封裝 matplotlib.dates 常用設定，避免每張圖重複配置

def format_date_axis_daily(ax, interval=4):
    """短期每日資料（≤ 5 週）：每 N 天標一個日期，格式 MM/DD

    Args:
        ax: matplotlib Axes
        interval: 標籤間隔天數（預設 4，避免擁擠）
    """
    import matplotlib.dates as mdates
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=interval))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))


def format_date_axis_weekly(ax):
    """中期每週資料（1-6 個月）：每週一標示，格式 MM/DD"""
    import matplotlib.dates as mdates
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))


def format_date_axis_monthly(ax, show_year_on_jan=True):
    """跨月／跨年資料：每月 1 日標示，1 月顯示年份

    Args:
        ax: matplotlib Axes
        show_year_on_jan: 是否在每年 1 月顯示完整年份（如「2025\\n1月」）
                         False 則只顯示「1月」
    """
    import matplotlib.dates as mdates
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    if show_year_on_jan:
        # 1 月顯示「YYYY\n1月」，其他月份只顯示「N月」
        def _fmt(x, pos=None):
            d = mdates.num2date(x)
            if d.month == 1:
                return f"{d.year}\n1月"
            return f"{d.month}月"
        from matplotlib.ticker import FuncFormatter
        ax.xaxis.set_major_formatter(FuncFormatter(_fmt))
    else:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%m月"))
