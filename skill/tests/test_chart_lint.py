"""
test_chart_lint.py — scripts/chart_lint.py 的測試(圖表 lint)。

三組資料:
  1. 標準範例(generate_examples.py 的每一張圖)── 不得出現任何「必修」
  2. 錯誤示範(generate_dont_vs_do.py,每張左 ✗ 右 ✓)── 左半必須被指定的
     規則抓到,右半不得出現「必修」
  3. 每條規則各自的小圖 ── 會觸發與不會觸發各一

只畫圖不存檔(命令列測試除外,寫在暫存資料夾)。需要 matplotlib + numpy;
有沒有 pytest 都能跑:

    python skill/tests/test_chart_lint.py
    pytest skill/tests/test_chart_lint.py
"""
import io
import os
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
EXAMPLES = Path(__file__).resolve().parent.parent / "assets" / "examples"
sys.path.insert(0, str(SCRIPTS))
import chart_lint as cl  # noqa: E402
import epidemic_palette as ep  # noqa: E402

ep.apply_style()


# ------------------------------------------------------------ 共用

def _rules(findings, level=None):
    return {f.rule for f in findings if level is None or f.level == level}


def _fig(**kwargs):
    ep.apply_style()
    fig, ax = plt.subplots(**kwargs)
    ax.set_title("測試圖", loc="left")
    return fig, ax


def _lint(fig):
    try:
        return cl.lint(fig)
    finally:
        plt.close(fig)


def _fade(hex_color, alpha):
    r, g, b = cl._rgb255(hex_color)
    return cl._hex(tuple(round(255 - alpha * (255 - v)) for v in (r, g, b)))


# ------------------------------------------------------------ 1. 標準範例

def _standard_example_results():
    import generate_examples as ge
    results = {}

    def save(fig, name):
        results[name] = cl.lint(fig)
        plt.close(fig)

    original, stdout = ge.save, sys.stdout
    ge.save, sys.stdout = save, io.StringIO()
    try:
        for name in sorted(dir(ge)):
            if name.endswith("_examples"):
                getattr(ge, name)()
    finally:
        ge.save, sys.stdout = original, stdout
        ep.apply_style()
    return results


def test_standard_examples_have_no_red_findings():
    results = _standard_example_results()
    on_disk = {p.stem for p in EXAMPLES.glob("*.png")}
    assert set(results) == on_disk, set(results) ^ on_disk
    red = {name: sorted(_rules(f, cl.RED)) for name, f in results.items()
           if _rules(f, cl.RED)}
    assert not red, red


# ------------------------------------------------------------ 2. 錯誤示範

# 每組錯誤示範的左半(DON'T)必須被這條規則抓到
DONT_EXPECTED = {
    "01-truncated-yaxis": ("bar-baseline", cl.RED),
    "02-red-as-categorical": ("accent-as-category", cl.RED),
    "03-rainbow-bars": ("off-palette-color", cl.RED),
    "04-decorated-pie": ("pie-shadow", cl.RED),
    "05-too-many-pie-slices": ("pie-too-many-slices", cl.RED),
    "06-spaghetti-vs-small-multiples": ("too-many-categories", cl.RED),
    "07-chartjunk-vs-minimal": ("top-right-spines", cl.RED),
    "08-sort-by-name-vs-value": ("ranking-not-sorted", cl.YELLOW),
}


def _dont_vs_do_results():
    import generate_dont_vs_do as gd
    results = {}

    def save_pair(fig, name):
        dont, do = [], []
        for ax in fig.axes:
            is_dont = ax.get_title(loc="left").startswith("DON'T")
            (dont if is_dont else do).extend(cl.lint_axes(ax))
        results[name] = (dont, do)
        plt.close(fig)

    original, stdout = gd.save_pair, sys.stdout
    gd.save_pair, sys.stdout = save_pair, io.StringIO()
    try:
        for name in sorted(dir(gd)):
            if name.startswith("pair_"):
                getattr(gd, name)()
    finally:
        gd.save_pair, sys.stdout = original, stdout
        ep.apply_style()
    return results


def test_dont_examples_are_caught_and_do_examples_pass():
    results = _dont_vs_do_results()
    assert set(results) == set(DONT_EXPECTED), set(results) ^ set(DONT_EXPECTED)
    for name, (rule, level) in DONT_EXPECTED.items():
        dont, do = results[name]
        assert rule in _rules(dont, level), (name, "DON'T 沒被抓到", _rules(dont))
        assert not _rules(do, cl.RED), (name, "DO 出現必修", _rules(do, cl.RED))
        assert rule not in _rules(do), (name, "DO 也觸發同一條", rule)


def test_chartjunk_example_also_reports_grid_and_background():
    dont, _ = _dont_vs_do_results()["07-chartjunk-vs-minimal"]
    assert {"vertical-grid", "background"} <= _rules(dont, cl.YELLOW)


# ------------------------------------------------------------ 3. 色票判定

def test_every_palette_color_is_recognised():
    sources = [ep.PRIMARY, ep.PRIMARY_LIGHT, ep.PRIMARY_DARK, ep.PRIMARY_DARKER,
               ep.PRIMARY_SCALE, ep.MONOCHROME, ep.CATEGORICAL, ep.CATEGORICAL_SCALES,
               ep.LINE_COLORS, ep.ACCENT, ep.NEUTRAL, ep.SEMANTIC,
               ep.SEQUENTIAL, ep.DIVERGING]
    for h in cl._flatten(sources):
        assert cl.classify(cl._rgb255(h))[0] is not None, h


def test_classify_families():
    assert cl.classify(cl._rgb255(ep.PRIMARY))[0] == "sage"
    assert cl.classify(cl._rgb255(ep.CATEGORICAL[1]))[0] == "slate"
    assert cl.classify(cl._rgb255(ep.CATEGORICAL[3]))[0] == "teal"
    assert cl.classify(cl._rgb255(ep.ACCENT["alert"]))[0] == "accent"
    assert cl.classify(cl._rgb255(ep.NEUTRAL["400"]))[0] == "neutral"
    assert cl.classify(cl._rgb255("#FFFFFF"))[0] == "neutral"


def test_tint_of_palette_color_counts_as_that_color():
    # M3 的未完整區段:色票色與白底混合
    assert cl.classify(cl._rgb255(_fade(ep.PRIMARY, 0.45)))[0] == "sage"
    assert cl.classify(cl._rgb255(_fade(ep.ACCENT["alert"], 0.45)))[0] == "accent"


def test_non_palette_colors_are_rejected():
    for h in ("#E74C3C", "#3498DB", "#FF0000", "#1F77B4", "#000000", "#00FF00"):
        assert cl.classify(cl._rgb255(h)) == (None, None), h


def test_off_palette_color():
    fig, ax = _fig()
    ax.bar(["甲", "乙", "丙"], [3, 5, 4], color="#3498DB")
    assert "off-palette-color" in _rules(_lint(fig), cl.RED)

    fig, ax = _fig()
    ax.bar(["甲", "乙", "丙"], [3, 5, 4], color=_fade(ep.PRIMARY, 0.45))
    ax.bar(["丁"], [2], color=ep.PRIMARY, alpha=0.45)
    assert "off-palette-color" not in _rules(_lint(fig))


# ------------------------------------------------------------ 3. 座標軸與邊框

def test_bar_baseline_vertical_and_horizontal():
    fig, ax = _fig()
    ax.barh(["甲", "乙", "丙"], [80, 90, 85], color=ep.PRIMARY)
    ax.set_xlim(70, 100)
    assert "bar-baseline" in _rules(_lint(fig), cl.RED)

    fig, ax = _fig()
    ax.bar(["甲", "乙", "丙"], [80, 90, 85], color=ep.PRIMARY)
    assert "bar-baseline" not in _rules(_lint(fig))


def test_bar_baseline_ignores_floating_bars_and_line_charts():
    fig, ax = _fig()
    ax.bar(["甲", "乙", "丙"], [5, 6, 4], bottom=[20, 22, 21], color=ep.PRIMARY)
    ax.set_ylim(15, 30)
    assert "bar-baseline" not in _rules(_lint(fig))

    fig, ax = _fig()
    ax.plot(range(10), [100 + i for i in range(10)], color=ep.PRIMARY_DARK)
    ax.set_ylim(90, 120)
    assert "bar-baseline" not in _rules(_lint(fig))


def test_top_right_spines():
    fig, ax = _fig()
    ax.bar(["甲", "乙"], [3, 5], color=ep.PRIMARY)
    ax.spines["right"].set_visible(True)
    assert "top-right-spines" in _rules(_lint(fig), cl.RED)

    fig, ax = _fig()
    ax.pie([60, 40], colors=ep.CATEGORICAL[:2], startangle=90, counterclock=False)
    assert "top-right-spines" not in _rules(_lint(fig))


def test_dual_axis_is_flagged_for_confirmation_not_as_spine_error():
    fig, ax = _fig()
    ax.bar(range(5), [3, 5, 4, 6, 7], color=ep.PRIMARY)
    ax2 = ax.twinx()
    ax2.spines["right"].set_visible(True)
    ax2.plot(range(5), [1, 2, 3, 2, 1], color=ep.LINE_COLORS["blue"])
    rules = _lint(fig)
    assert "dual-axis" in _rules(rules, cl.YELLOW)
    assert "top-right-spines" not in _rules(rules)


def test_3d_axes():
    fig = plt.figure()
    ax = fig.add_subplot(projection="3d")
    ax.set_title("3D")
    ax.bar([1, 2, 3], [3, 5, 4], color=ep.PRIMARY)
    assert "no-3d" in _rules(_lint(fig), cl.RED)


def test_vertical_grid_only_flagged_on_vertical_bars():
    fig, ax = _fig()
    ax.bar(["甲", "乙"], [3, 5], color=ep.PRIMARY)
    ax.grid(True, axis="both")
    assert "vertical-grid" in _rules(_lint(fig), cl.YELLOW)

    fig, ax = _fig()
    ax.scatter([1, 2, 3], [3, 5, 4], color=ep.PRIMARY)
    ax.grid(True, axis="both")
    assert "vertical-grid" not in _rules(_lint(fig))


def test_date_as_text():
    fig, ax = _fig()
    ax.bar(["5/1", "5/2", "5/3", "5/4"], [3, 5, 4, 6], color=ep.PRIMARY)
    assert "date-as-text" in _rules(_lint(fig), cl.RED)

    fig, ax = _fig()
    ax.bar(["2026-05-01", "2026-05-02", "2026-05-03"], [3, 5, 4], color=ep.PRIMARY)
    assert "date-as-text" in _rules(_lint(fig), cl.RED)

    fig, ax = _fig()
    days = [date(2026, 5, 1) + timedelta(days=i) for i in range(4)]
    ax.bar(days, [3, 5, 4, 6], color=ep.PRIMARY)
    assert "date-as-text" not in _rules(_lint(fig))

    fig, ax = _fig()
    ax.bar(["教育", "社福", "經發", "1月"], [3, 5, 4, 6], color=ep.PRIMARY)
    assert "date-as-text" not in _rules(_lint(fig))


# ------------------------------------------------------------ 3. 強調色、類別數

def test_accent_share_levels():
    def bars(n_red):
        fig, ax = _fig()
        colors = [ep.ACCENT["alert"]] * n_red + [ep.NEUTRAL["400"]] * (10 - n_red)
        ax.bar(range(10), range(1, 11), color=colors)
        return _lint(fig)

    assert not {"accent-share", "accent-as-category"} & _rules(bars(1))
    assert "accent-share" in _rules(bars(3), cl.YELLOW)
    assert "accent-as-category" in _rules(bars(6), cl.RED)


def test_threshold_line_does_not_count_as_accent_series():
    fig, ax = _fig()
    ax.plot(range(12), [3, 4, 6, 9, 12, 14, 13, 10, 8, 6, 5, 4], color=ep.PRIMARY_DARK)
    ax.axhline(10, color=ep.ACCENT["alert"], linestyle="--")
    assert not {"accent-share", "accent-as-category"} & _rules(_lint(fig))


def test_line_mustard():
    fig, ax = _fig()
    ax.plot(range(6), [1, 3, 2, 4, 3, 5], color=ep.CATEGORICAL[2])
    assert "line-mustard" in _rules(_lint(fig), cl.RED)

    fig, ax = _fig()
    ax.plot(range(6), [1, 3, 2, 4, 3, 5], color=ep.LINE_COLORS["yellow"])
    ax.bar(range(6), [1, 1, 1, 1, 1, 1], color=ep.CATEGORICAL[2])
    assert "line-mustard" not in _rules(_lint(fig))


def _labelled_lines(colors):
    fig, ax = _fig()
    for i, c in enumerate(colors):
        ax.plot(range(6), [i + j % 3 for j in range(6)], color=c, label=f"序列 {i}")
    return _lint(fig)


def test_too_many_categories():
    six = ep.CATEGORICAL
    assert "too-many-categories" not in _rules(_labelled_lines(six))
    assert "too-many-categories" in _rules(_labelled_lines(six + six[:1]), cl.RED)
    assert "too-many-categories" in _rules(_labelled_lines(six + six[:2]), cl.RED)


def test_monochrome_scale_allows_seven_but_not_eight():
    seven = ep.MONOCHROME["scale_7"]
    assert len(seven) == 7
    assert "too-many-categories" not in _rules(_labelled_lines(seven))
    assert "too-many-categories" in _rules(_labelled_lines(seven + seven[:1]), cl.RED)


def test_many_unlabelled_lines_ask_for_confirmation():
    fig, ax = _fig()
    for i in range(9):
        ax.plot(range(6), [i + j % 3 for j in range(6)], color=ep.CATEGORICAL[i % 6])
    assert "many-lines" in _rules(_lint(fig), cl.YELLOW)

    fig, ax = _fig()  # small multiples 常見:多條灰色背景線 + 一條焦點
    for i in range(9):
        ax.plot(range(6), [i + j % 3 for j in range(6)], color=ep.NEUTRAL["300"])
    ax.plot(range(6), [5, 6, 7, 6, 5, 4], color=ep.PRIMARY_DARK)
    assert "many-lines" not in _rules(_lint(fig))


def test_slate_and_teal_together():
    fig, ax = _fig()
    ax.plot(range(6), [1, 3, 2, 4, 3, 5], color=ep.LINE_COLORS["blue"])
    ax.plot(range(6), [2, 2, 3, 3, 4, 4], color=ep.LINE_COLORS["teal"])
    assert "slate-teal-together" in _rules(_lint(fig), cl.YELLOW)

    fig, ax = _fig()  # 已用不同線型與標記區分
    ax.plot(range(6), [1, 3, 2, 4, 3, 5], color=ep.LINE_COLORS["blue"], marker="o")
    ax.plot(range(6), [2, 2, 3, 3, 4, 4], color=ep.LINE_COLORS["teal"],
            marker="s", linestyle="--")
    assert "slate-teal-together" not in _rules(_lint(fig))


def test_rainbow_bars_with_palette_colors():
    fig, ax = _fig()
    ax.bar(list("甲乙丙丁戊己"), [3, 5, 4, 6, 2, 5], color=ep.CATEGORICAL)
    assert "rainbow-bars" in _rules(_lint(fig), cl.YELLOW)

    fig, ax = _fig()
    colors = [ep.NEUTRAL["400"]] * 5 + [ep.PRIMARY]
    ax.bar(list("甲乙丙丁戊己"), [3, 5, 4, 6, 2, 5], color=colors)
    assert "rainbow-bars" not in _rules(_lint(fig))


def test_ranking_sort_ignores_stacked_and_pyramid():
    fig, ax = _fig()
    ax.barh(list("甲乙丙丁"), [3, 5, 4, 6], color=ep.PRIMARY)
    ax.barh(list("甲乙丙丁"), [1, 1, 1, 1], left=[3, 5, 4, 6], color=ep.CATEGORICAL[1])
    assert "ranking-not-sorted" not in _rules(_lint(fig))

    fig, ax = _fig()
    ax.barh(list("甲乙丙丁"), [-3, 5, -4, 6], color=ep.PRIMARY)
    assert "ranking-not-sorted" not in _rules(_lint(fig))


# ------------------------------------------------------------ 3. 色階、圓餅

def _heatmap(cmap):
    fig, ax = _fig()
    ax.imshow([[1, 2, 3], [4, 5, 6]], cmap=cmap)
    return _lint(fig)


def test_colormap():
    assert "off-palette-colormap" in _rules(_heatmap("viridis"), cl.RED)
    assert "off-palette-colormap" in _rules(_heatmap("jet"), cl.RED)
    seq = LinearSegmentedColormap.from_list("epi_seq", ep.SEQUENTIAL)
    div = LinearSegmentedColormap.from_list("epi_div", ep.DIVERGING)
    assert not {"off-palette-colormap", "diverging-white-center"} & _rules(_heatmap(seq))
    assert not {"off-palette-colormap", "diverging-white-center"} & _rules(_heatmap(div))


def test_diverging_colormap_with_white_center():
    white_center = LinearSegmentedColormap.from_list(
        "bad_div", [ep.DIVERGING[0], "#FFFFFF", ep.DIVERGING[-1]])
    assert "diverging-white-center" in _rules(_heatmap(white_center), cl.RED)


def test_pie_order():
    fig, ax = _fig()
    ax.pie([20, 50, 30], colors=ep.CATEGORICAL[:3], startangle=90, counterclock=False)
    rules = _rules(_lint(fig))
    assert "pie-not-sorted" in rules and "pie-start-angle" not in rules

    fig, ax = _fig()
    ax.pie([50, 30, 20], colors=ep.CATEGORICAL[:3])
    rules = _rules(_lint(fig))
    assert "pie-start-angle" in rules and "pie-not-sorted" not in rules

    fig, ax = _fig()
    ax.pie([50, 30, 20], colors=ep.CATEGORICAL[:3], startangle=90, counterclock=False)
    assert not {"pie-start-angle", "pie-not-sorted", "pie-too-many-slices",
                "pie-shadow", "pie-explode"} & _rules(_lint(fig))


# ------------------------------------------------------------ 3. 整張圖層級

def test_title():
    ep.apply_style()
    fig, ax = plt.subplots()
    ax.bar(["甲", "乙"], [3, 5], color=ep.PRIMARY)
    assert "no-title" in _rules(cl.lint(fig), cl.RED)
    fig.suptitle("每日新增確診")
    assert "no-title" not in _rules(_lint(fig))


def test_source():
    fig, ax = _fig()
    ax.bar(["甲", "乙"], [3, 5], color=ep.PRIMARY)
    assert "no-source" in _rules(cl.lint(fig), cl.YELLOW)
    fig.text(0.01, 0.01, "資料來源:傳染病通報系統(虛構)", fontsize=8)
    assert "no-source" not in _rules(_lint(fig))


def _with_source(text):
    fig, ax = _fig()
    ax.bar(["甲", "乙"], [3, 5], color=ep.PRIMARY)
    fig.text(0.01, 0.01, text, fontsize=8)
    return _rules(_lint(fig))


def test_file_name_is_not_a_source():
    for text in ("資料來源:04-city-rates.csv", "資料來源：data/cases_2026.xlsx",
                 "Source: weekly.CSV", "出處:export.json(內部)"):
        rules = _with_source(text)
        assert "source-is-filename" in rules and "no-source" not in rules, text
    for text in ("資料來源:傳染病通報系統(虛構),2026/5/1–5/28",
                 "Source: National Notifiable Disease Surveillance System, v2.1",
                 "資料來源:衛生局 115.5.28 新聞稿"):
        assert not {"source-is-filename", "no-source"} & _with_source(text), text
    # 沒有「來源」字樣的文字裡出現檔名,不算資料來源
    assert "source-is-filename" not in _with_source("詳見 appendix.csv")


def _monthly_bars(tick_every, rotation=0, width=9.5):
    """24 個月的每月直條;tick_every=1 逐月標示(1 月帶年份),3 為每季標一次"""
    from datetime import date
    import matplotlib.dates as mdates
    months = [date(2025 + i // 12, i % 12 + 1, 1) for i in range(24)]
    fig, ax = plt.subplots(figsize=(width, 4.8))
    ax.bar(months, range(1, 25), color=ep.PRIMARY, width=22)
    shown = months[::tick_every]
    ax.set_xticks([mdates.date2num(d) for d in shown])
    ax.set_xticklabels([f"{d.year} {d.month}月" if d.month == 1 else f"{d.month}月"
                        for d in shown], rotation=rotation)
    ax.set_title("每月病例數", loc="left")
    return fig


def test_tick_labels_overlap():
    # 逐月標 24 個月:沒有真的重疊,但「12月」與「2026 1月」幾乎相連(實際出過的問題)
    findings = _lint(_monthly_bars(1))
    hit = [f for f in findings if f.rule == "tick-labels-overlap"]
    assert len(hit) == 1 and hit[0].level == cl.RED, findings
    assert "X 軸" in hit[0].message and "12月」與「2026 1月" in hit[0].message, hit[0].message
    # 圖更窄時標籤真的重疊
    msg = [f.message for f in _lint(_monthly_bars(1, width=5))
           if f.rule == "tick-labels-overlap"]
    assert msg and "互相重疊" in msg[0], msg
    # 每季標一次就沒事;斜放的標籤無法用外框判斷,不回報
    assert "tick-labels-overlap" not in _rules(_lint(_monthly_bars(3)))
    assert "tick-labels-overlap" not in _rules(_lint(_monthly_bars(1, rotation=45)))
    # Y 軸:類別太多、圖太矮
    fig, ax = plt.subplots(figsize=(6, 2))
    ax.barh([f"第 {i} 區" for i in range(30)], range(30, 0, -1), color=ep.PRIMARY)
    ax.set_title("各區病例數", loc="left")
    assert any(f.rule == "tick-labels-overlap" and "Y 軸" in f.message for f in _lint(fig))


def test_small_text():
    fig, ax = _fig()
    ax.bar(["甲", "乙"], [3, 5], color=ep.PRIMARY)
    ax.text(0, 3, "標註", fontsize=6)
    assert "text-too-small" in _rules(_lint(fig), cl.RED)

    fig, ax = _fig()
    ax.bar(["甲", "乙"], [3, 5], color=ep.PRIMARY)
    ax.tick_params(labelsize=6)
    assert "text-too-small" in _rules(_lint(fig), cl.RED)

    fig, ax = _fig()
    ax.bar(["甲", "乙"], [3, 5], color=ep.PRIMARY)
    ax.text(0, 3, "標註", fontsize=8)
    ax.tick_params(labelsize=8)
    assert "text-too-small" not in _rules(_lint(fig))


def test_figure_background():
    fig, ax = _fig()
    ax.bar(["甲", "乙"], [3, 5], color=ep.PRIMARY)
    fig.set_facecolor("#DDDDDD")
    assert "background" in _rules(_lint(fig), cl.YELLOW)


# ------------------------------------------------------------ 介面與命令列

def _png_bytes(lint_first):
    fig, ax = _fig(figsize=(6, 3))
    days = [date(2026, 5, 1) + timedelta(days=i) for i in range(14)]
    ax.bar(days, [3, 5, 4, 6, 7, 5, 4, 6, 8, 9, 7, 6, 5, 4], color=ep.PRIMARY)
    ax.plot(days, [4] * 14, color=ep.PRIMARY_DARKER)
    ep.format_date_axis_daily(ax, interval=4)
    if lint_first:
        cl.lint(fig)
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def test_lint_does_not_change_the_figure():
    assert _png_bytes(lint_first=True) == _png_bytes(lint_first=False)


def test_report_starts_with_status_word():
    assert cl.format_report([]).startswith("pass:")
    yellow = cl.Finding(cl.YELLOW, "no-source", "整張圖", "訊息", "§9")
    red = cl.Finding(cl.RED, "no-title", "整張圖", "訊息", "§9")
    assert cl.format_report([yellow]).startswith("warn:")
    report = cl.format_report([red, yellow], "a.png")
    assert report.startswith("fail: 1 項必修、1 項需判斷 ── a.png")
    assert "[必修] no-title" in report and "[需判斷] no-source" in report


def test_rule_crash_becomes_a_finding_not_an_exception():
    def _rule_broken(ax, marks, where):
        raise RuntimeError("沒見過的物件")
        yield  # pragma: no cover

    cl.AXES_RULES.append(_rule_broken)
    try:
        fig, ax = _fig()
        ax.bar(["甲", "乙"], [3, 5], color="#3498DB")
        findings = _lint(fig)
    finally:
        cl.AXES_RULES.remove(_rule_broken)
    assert "lint-error" in _rules(findings, cl.YELLOW)
    assert "off-palette-color" in _rules(findings, cl.RED)   # 其他規則照常執行


def test_rule_list_matches_the_rules_in_the_code():
    import re
    source = (SCRIPTS / "chart_lint.py").read_text(encoding="utf-8")
    emitted = set(re.findall(r'Finding\((RED|YELLOW), "([a-z0-9-]+)"', source))
    emitted = {(rule, cl.RED if lv == "RED" else cl.YELLOW) for lv, rule in emitted}
    listed = {(rule, level) for rule, level, _ in cl.RULES}
    assert emitted == listed, emitted ^ listed
    assert len(cl.RULES) == len({rule for rule, _, _ in cl.RULES})   # 代號不重複
    listing = cl.format_rules()
    assert all(rule in listing for rule, _, _ in cl.RULES)


def test_red_findings_are_listed_first():
    fig, ax = _fig()
    ax.bar(["甲", "乙", "丙"], [80, 90, 85], color="#3498DB")
    ax.set_ylim(70, 100)
    levels = [f.level for f in _lint(fig)]
    assert cl.RED in levels and cl.YELLOW in levels
    assert levels == sorted(levels, key=lambda lv: lv != cl.RED)


_SCRIPT_HEAD = """
import sys
sys.path.insert(0, {scripts!r})
import matplotlib.pyplot as plt
from epidemic_palette import PRIMARY, apply_style
apply_style()
fig, ax = plt.subplots()
ax.set_title("每日新增確診", loc="left")
"""


def _run_cli(body, name="chart.py"):
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / name
        script.write_text(_SCRIPT_HEAD.format(scripts=str(SCRIPTS)) + body, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / "chart_lint.py"), str(script)],
            cwd=tmp, capture_output=True, text=True, encoding="utf-8",
            env=dict(os.environ, PYTHONIOENCODING="utf-8", MPLBACKEND="Agg"),
        )
        return proc.returncode, proc.stdout, sorted(p.name for p in Path(tmp).glob("*.png"))


def test_cli_fails_on_red_and_still_saves_the_chart():
    code, out, pngs = _run_cli(
        "ax.bar(['a', 'b', 'c'], [80, 90, 85], color=PRIMARY)\n"
        "ax.set_ylim(70, 100)\n"
        "fig.savefig('bad.png')\n")
    assert code == 1, out
    assert out.startswith("fail:") and "bar-baseline" in out and "bad.png" in out
    assert pngs == ["bad.png"]


def test_cli_passes_without_red():
    code, out, pngs = _run_cli(
        "ax.bar(['a', 'b', 'c'], [80, 90, 85], color=PRIMARY)\n"
        "fig.text(0.01, 0.01, '資料來源:虛構', fontsize=8)\n"
        "fig.savefig('good.png')\n")
    assert code == 0, out
    assert out.startswith("pass:") and pngs == ["good.png"]


def test_cli_checks_figures_that_were_never_saved():
    code, out, pngs = _run_cli("ax.bar(['a', 'b'], [8, 9], color='#3498DB')\n")
    assert code == 1 and "未存檔" in out and "off-palette-color" in out and pngs == []


def test_cli_reports_script_errors_and_missing_files():
    code, out, _ = _run_cli("raise ValueError('boom')\n")
    assert code == 2 and out.startswith("failed:") and "boom" in out
    proc = subprocess.run([sys.executable, str(SCRIPTS / "chart_lint.py"), "nope.py"],
                          capture_output=True, text=True, encoding="utf-8",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    assert proc.returncode == 2 and proc.stdout.startswith("failed:")


# ------------------------------------------------------------ 直接執行

def _run_all():
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  ✓ {name}")
        except Exception as e:                            # noqa: BLE001
            failed += 1
            print(f"  ✗ {name}: {type(e).__name__}: {e}")
        finally:
            plt.close("all")
    print(f"\n  chart_lint:共 {len(tests)} 項  ✓ {len(tests) - failed}  ✗ {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(_run_all())
