"""
generate_m3_drafts.py
RFC 2026-12-01(資料完整性 modifier,M3)Draft 階段的候選對照圖

執行方式(從 repo 根目錄):
    python3 skill/assets/examples/_drafts/generate_m3_drafts.py

輸出(本目錄):
    m3-completeness-A-bar-fill-options.png   直條未完整區段:淺色 / 斜紋 / 淺色+斜紋
    m3-completeness-B-ma-options.png         移動平均線:截斷 / 虛線延伸
    m3-completeness-C-missing-values.png     缺值:DON'T(連線、補 0)vs DO(斷線、留空標註)

資料皆為虛構。M3 已於 2026-12-22 採納為 Active:定稿範例由
skill/scripts/generate_examples.py 的 data_completeness_examples() 生成,
本腳本只保留定稿前的候選對照圖作為決策紀錄。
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
    apply_style, trailing_ma, format_date_axis_daily,
)

apply_style()

N_DAYS = 42
N_INCOMPLETE = 7   # 虛構疾病的未完整天數;實務依疾病與通報管道而異
END_DATE = date(2026, 11, 30)
# 通報完整度(由舊到新):越接近今日越不完整
COMPLETENESS = [0.95, 0.90, 0.80, 0.68, 0.55, 0.40, 0.22]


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


if __name__ == "__main__":
    print("[M3 drafts — 候選對照]")
    fig_a()
    fig_b()
    fig_c()
