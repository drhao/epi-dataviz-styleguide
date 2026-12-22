"""
generate_m3_drafts.py
RFC 2026-12-01(資料完整性 modifier,M3)Draft 階段的候選對照圖

執行方式(從 repo 根目錄):
    python3 skill/assets/examples/_drafts/generate_m3_drafts.py

輸出(本目錄):
    m3-completeness-A-bar-fill-options.png   直條未完整區段:淺色 / 斜紋 / 淺色+斜紋
    m3-completeness-B-ma-options.png         移動平均線:截斷 / 虛線延伸
    m3-completeness-C-missing-values.png     缺值:DON'T(連線、補 0)vs DO(斷線、留空標註)

Pilot 範例(依 RFC v3 定稿,使用 epidemic_palette 的 M3 輔助函式):
    m3a-completeness-daily-incomplete.png    每日直條 + 移動平均,尾端未完整(淺色 + 虛線延伸)
    m3b-completeness-missing-values.png      每週折線 + 移動平均,序列中間缺值
    m3c-completeness-mono-alpha.png          Pattern E 單色堆疊,未完整區段各層維持原色、降低不透明度

資料皆為虛構。採納為 Active 後,定稿版本移至 skill/scripts/generate_examples.py。
"""
import os
import sys
from datetime import date, timedelta

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "scripts"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from epidemic_palette import (
    PRIMARY, PRIMARY_LIGHT, PRIMARY_DARK, PRIMARY_DARKER, NEUTRAL, ACCENT,
    MONOCHROME,
    apply_style, trailing_ma, format_date_axis_daily,
    split_incomplete, mark_incomplete,
)

apply_style()

N_DAYS = 42
N_INCOMPLETE = 7   # 虛構疾病的未完整天數;實務依疾病與通報管道而異
END_DATE = date(2026, 11, 30)
# 通報完整度(由舊到新):越接近今日越不完整
COMPLETENESS = [0.95, 0.90, 0.80, 0.68, 0.55, 0.40, 0.22]
INCOMPLETE_ALPHA = 0.45   # Pattern E:未完整區段各層原色的不透明度


def make_data():
    """上升中的疫情;最後 7 日因通報延遲而偏低,看起來像「下降」"""
    rng = np.random.default_rng(7)
    dates = [END_DATE - timedelta(days=N_DAYS - 1 - i) for i in range(N_DAYS)]
    true = 400 + np.arange(N_DAYS) * 28 + rng.integers(-60, 60, N_DAYS)
    weekend = np.array([0.72 if d.weekday() >= 5 else 1.0 for d in dates])
    true = (true * weekend).astype(int)
    reported = true.copy()
    reported[-N_INCOMPLETE:] = (
        true[-N_INCOMPLETE:] * np.array(COMPLETENESS)).astype(int)
    return dates, reported


def fade(hex_color, alpha=INCOMPLETE_ALPHA):
    """與白色混色,得到等效於該不透明度的實色(避免格線從半透明直條透出)"""
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(c * alpha + 255 * (1 - alpha)):02X}" for c in rgb)


def save(fig, name):
    path = os.path.join(HERE, f"{name}.png")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✓ {name}.png")


def draw_boundary(ax, dates, ymax, label=True):
    """界線:垂直細線 + 文字標註(說明依據,不單靠顏色)"""
    cut = dates[-N_INCOMPLETE]
    x = cut - timedelta(hours=12)
    ax.axvline(x, color=NEUTRAL["500"], linewidth=1, linestyle=(0, (4, 3)))
    if label:
        ax.text(x + timedelta(hours=20), ymax * 0.985,
                f"近 {N_INCOMPLETE} 日資料\n尚未完整", ha="left", va="top",
                fontsize=9, color=NEUTRAL["700"], linespacing=1.35)


def draw_bars(ax, dates, vals, style):
    k = N_INCOMPLETE
    ax.bar(dates[:-k], vals[:-k], color=PRIMARY, width=0.75, label="每日新增")
    if style == "tint":
        ax.bar(dates[-k:], vals[-k:], color=PRIMARY_LIGHT, width=0.75,
               label="每日新增(尚未完整)")
    elif style == "hatch":
        ax.bar(dates[-k:], vals[-k:], facecolor="white", edgecolor=PRIMARY,
               hatch="////", linewidth=0.8, width=0.75,
               label="每日新增(尚未完整)")
    elif style == "tint+hatch":
        ax.bar(dates[-k:], vals[-k:], facecolor=PRIMARY_LIGHT,
               edgecolor=PRIMARY, hatch="////", linewidth=0, width=0.75,
               label="每日新增(尚未完整)")
    elif style == "none":
        ax.bar(dates[-k:], vals[-k:], color=PRIMARY, width=0.75)


def draw_ma(ax, dates, vals, style):
    k = N_INCOMPLETE
    ma = trailing_ma(list(vals), 7)
    if style == "full":
        ax.plot(dates, ma, color=PRIMARY_DARKER, linewidth=2.5,
                label="7 日移動平均")
        return
    ax.plot(dates[:-k], ma[:-k], color=PRIMARY_DARKER, linewidth=2.5,
            label="7 日移動平均")
    if style == "dashed":
        ax.plot(dates[-k - 1:], ma[-k - 1:], color=PRIMARY_DARKER,
                linewidth=2, linestyle=(0, (4, 3)),
                label="7 日移動平均(含未完整資料)")
    elif style == "truncate":
        ax.plot([dates[-k - 1]], [ma[-k - 1]], marker="o", markersize=5,
                color=PRIMARY_DARKER)


def finish(ax, dates, title, ymax):
    ax.set_title(title, loc="left", fontsize=12)
    ax.set_ylim(0, ymax)
    format_date_axis_daily(ax, interval=7)


def fig_a():
    """A. 直條未完整區段的填色選項(MA 一律虛線延伸,只比較直條樣式)"""
    dates, vals = make_data()
    ymax = max(vals) * 1.18
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.6), sharey=True)
    opts = [("tint", "A1 淺色(PRIMARY_LIGHT)"),
            ("hatch", "A2 斜紋(白底 + 主色斜線)"),
            ("tint+hatch", "A3 淺色 + 斜紋")]
    for ax, (style, title) in zip(axes, opts):
        draw_bars(ax, dates, vals, style)
        draw_ma(ax, dates, vals, "dashed")
        draw_boundary(ax, dates, ymax)
        finish(ax, dates, title, ymax)
    axes[0].set_ylabel("新增確診數")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, bbox_to_anchor=(0.5, -0.06))
    fig.suptitle("M3 候選 A:未完整區段的直條樣式", x=0.01, ha="left",
                 fontsize=14, fontweight="semibold")
    fig.tight_layout(rect=(0, 0.02, 1, 0.95))
    save(fig, "m3-completeness-A-bar-fill-options")


def fig_b():
    """B. 移動平均線在未完整區段的處理(直條一律淺色,只比較 MA)"""
    dates, vals = make_data()
    ymax = max(vals) * 1.18
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.6), sharey=True)
    opts = [("none", "full", "✗ 未標示:看起來像「疫情反轉下降」", False),
            ("tint", "truncate", "B1 MA 在界線截斷", True),
            ("tint", "dashed", "B2 MA 改虛線延伸", True)]
    for ax, (bar_style, ma_style, title, boundary) in zip(axes, opts):
        draw_bars(ax, dates, vals, bar_style)
        draw_ma(ax, dates, vals, ma_style)
        if boundary:
            draw_boundary(ax, dates, ymax)
        finish(ax, dates, title, ymax)
    axes[0].set_title(axes[0].get_title(loc="left").replace("✗ ", "DON'T  "),
                      loc="left", fontsize=12, color=ACCENT["terracotta"])
    axes[0].set_ylabel("新增確診數")
    h, l = axes[2].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, bbox_to_anchor=(0.5, -0.06))
    fig.suptitle("M3 候選 B:移動平均線在未完整區段的處理", x=0.01, ha="left",
                 fontsize=14, fontweight="semibold")
    fig.tight_layout(rect=(0, 0.02, 1, 0.95))
    save(fig, "m3-completeness-B-ma-options")


def fig_c():
    """C. 缺值:DON'T(連線跨過 / 以 0 代替)vs DO(斷線 + 留空標註)"""
    rng = np.random.default_rng(11)
    n = 26
    weeks = [date(2026, 6, 1) + timedelta(weeks=i) for i in range(n)]
    vals = (60 + 45 * np.sin(np.linspace(0.2, 2.9, n))
            + rng.integers(-6, 6, n)).astype(float)
    gap = slice(11, 15)   # 4 週未通報(虛構:系統轉換)
    with_nan = vals.copy(); with_nan[gap] = np.nan
    with_zero = vals.copy(); with_zero[gap] = 0
    keep = ~np.isnan(with_nan)
    ymax = 125

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.4), sharey=True)

    ax = axes[0]
    ax.plot(np.array(weeks)[keep], vals[keep], color=PRIMARY_DARK, linewidth=2.5)
    ax.set_title("DON'T  直接連線跨過缺值", loc="left", fontsize=12,
                 color=ACCENT["terracotta"])

    ax = axes[1]
    ax.plot(weeks, with_zero, color=PRIMARY_DARK, linewidth=2.5)
    ax.set_title("DON'T  以 0 代替缺值", loc="left", fontsize=12,
                 color=ACCENT["terracotta"])

    ax = axes[2]
    ax.plot(weeks, with_nan, color=PRIMARY_DARK, linewidth=2.5)
    for i in (gap.start - 1, gap.stop):   # 斷點加標記,讓端點明確
        ax.plot([weeks[i]], [vals[i]], marker="o", markersize=5,
                color=PRIMARY_DARK)
    x0 = weeks[gap.start] - timedelta(days=3.5)
    x1 = weeks[gap.stop - 1] + timedelta(days=3.5)
    ax.axvspan(x0, x1, color=NEUTRAL["100"], zorder=0)
    ax.text(x0 + (x1 - x0) / 2, ymax * 0.5, "無資料\n(未通報)", ha="center",
            va="center", fontsize=9, color=NEUTRAL["600"], linespacing=1.35)
    ax.set_title("DO  折線斷開 + 標註原因", loc="left", fontsize=12)

    import matplotlib.dates as mdates
    for ax in axes:
        ax.set_ylim(0, ymax)
        ax.xaxis.set_major_locator(mdates.MonthLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%-m月"))
    axes[0].set_ylabel("每週通報數")
    fig.suptitle("M3 候選 C:序列中間的缺值", x=0.01, ha="left",
                 fontsize=14, fontweight="semibold")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    save(fig, "m3-completeness-C-missing-values")


# ============== Pilot 範例(RFC v3 定稿做法)==============

def pilot_a():
    """m3a:每日直條 + 7 日移動平均,尾端未完整 —— 淺色直條 + 虛線延伸 + 界線標註"""
    dates, vals = make_data()
    k = N_INCOMPLETE
    ma = trailing_ma(list(vals), 7)
    d_ok, d_inc = split_incomplete(dates, k)
    v_ok, v_inc = split_incomplete(list(vals), k)

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.bar(d_ok, v_ok, color=PRIMARY, width=0.75, label="每日新增")
    ax.bar(d_inc, v_inc, color=PRIMARY_LIGHT, width=0.75,
           label="每日新增(尚未完整)")
    ax.plot(dates[:-k], ma[:-k], color=PRIMARY_DARKER, linewidth=2.5,
            label="7 日移動平均")
    ax.plot(dates[-k - 1:], ma[-k - 1:], color=PRIMARY_DARKER, linewidth=2,
            linestyle=(0, (4, 3)), label="7 日移動平均(含未完整資料)")
    ax.set_ylim(0, max(vals) * 1.18)
    mark_incomplete(ax, d_inc[0] - timedelta(hours=12), n=k)
    ax.set_ylabel("新增確診數")
    ax.set_title("每日新增確診(尾端資料尚未完整)", loc="left")
    format_date_axis_daily(ax, interval=7)
    ax.legend(loc="upper left")
    save(fig, "m3a-completeness-daily-incomplete")


def pilot_b():
    """m3b:每週折線 + 移動平均,序列中間缺值 —— 斷線、端點標記、背景帶標註"""
    import matplotlib.dates as mdates
    rng = np.random.default_rng(11)
    n = 26
    weeks = [date(2026, 6, 1) + timedelta(weeks=i) for i in range(n)]
    vals = (60 + 45 * np.sin(np.linspace(0.2, 2.9, n))
            + rng.integers(-6, 6, n)).astype(float)
    g0, g1 = 11, 15                      # 4 週未通報(虛構:系統轉換)
    vals[g0:g1] = np.nan
    ma = trailing_ma(list(vals), 4, decimals=1)   # 窗口含缺值 → NaN,線段自動斷開

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(weeks, vals, color=NEUTRAL["400"], linewidth=1.5, label="每週通報數")
    ax.plot(weeks, ma, color=PRIMARY_DARK, linewidth=2.5, label="4 週移動平均")
    for i in (g0 - 1, g1):               # 原始序列斷點
        ax.plot([weeks[i]], [vals[i]], marker="o", markersize=4,
                color=NEUTRAL["400"])
    valid = [i for i, v in enumerate(ma) if v == v]
    for i in (max(j for j in valid if j < g0), min(j for j in valid if j >= g1)):
        ax.plot([weeks[i]], [ma[i]], marker="o", markersize=5,
                color=PRIMARY_DARK)       # 移動平均斷點
    x0 = weeks[g0] - timedelta(days=3.5)
    x1 = weeks[g1 - 1] + timedelta(days=3.5)
    ax.axvspan(x0, x1, color=NEUTRAL["100"], zorder=0)
    ax.text(x0 + (x1 - x0) / 2, 62, "無資料\n(系統轉換)", ha="center",
            va="center", fontsize=9, color=NEUTRAL["600"], linespacing=1.35)
    ax.set_ylim(0, 125)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%-m月"))
    ax.set_ylabel("每週通報數")
    ax.set_title("每週通報數(9 月有 4 週無資料)", loc="left")
    ax.legend(loc="upper left")
    save(fig, "m3b-completeness-missing-values")


def pilot_c():
    """m3c:Pattern E 單色堆疊(重症在底),未完整區段各層維持原色、降低不透明度"""
    rng = np.random.default_rng(3)
    n, k = 12, 2
    weeks = [date(2026, 9, 7) + timedelta(weeks=i) for i in range(n)]
    labels = [f"{d.month}/{d.day}" for d in weeks]
    total = (300 + np.arange(n) * 45 + rng.integers(-25, 25, n)).astype(float)
    total[-k:] *= np.array([0.72, 0.38])
    layers = [("重症", 0.12), ("中症", 0.28), ("輕症", 0.60)]   # 由底到頂
    colors = MONOCHROME["scale_3"][::-1]                       # 最深在底

    fig, ax = plt.subplots(figsize=(9, 4.5))
    x = np.arange(n)
    bottom = np.zeros(n)
    for (name, share), color in zip(layers, colors):
        v = total * share
        ax.bar(x[:-k], v[:-k], bottom=bottom[:-k], color=color, width=0.65,
               label=name)
        ax.bar(x[-k:], v[-k:], bottom=bottom[-k:], color=fade(color),
               width=0.65)
        bottom += v
    from matplotlib.patches import Patch
    handles, names = ax.get_legend_handles_labels()
    handles.append(Patch(facecolor=fade(colors[1])))
    names.append("尚未完整")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, max(bottom) * 1.2)
    mark_incomplete(ax, n - k - 0.5, n=k, unit="週")
    ax.set_ylabel("每週住院數")
    ax.set_title("每週住院數依嚴重度(尾端資料尚未完整)", loc="left")
    ax.legend(handles[::-1][1:] + handles[-1:], names[::-1][1:] + names[-1:],
              loc="upper left")
    save(fig, "m3c-completeness-mono-alpha")


if __name__ == "__main__":
    print("[M3 drafts — 候選對照]")
    fig_a()
    fig_b()
    fig_c()
    print("[M3 drafts — Pilot 範例]")
    pilot_a()
    pilot_b()
    pilot_c()
