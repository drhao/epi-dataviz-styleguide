"""
chart_lint.py
檢查 matplotlib 圖表是否符合「疫情資料視覺化指引」中**量得出來**的規則。

只回報事實,不評美醜。分兩級:

    必修(red)      規範明文要求或禁止,而且從圖表物件就能確定
    需判斷(yellow)  要知道資料的意義才能判斷,由畫圖的人自己決定:修掉,
                    或保留並在交付時說明理由(不是回頭去問使用者)

用法一 ── 檢查一支會存圖的腳本(不必改程式;每次 savefig 時檢查那張圖):

    python3 chart_lint.py my_chart.py [腳本自己的參數...]

用法二 ── 在程式裡檢查一張圖:

    from chart_lint import lint, format_report
    print(format_report(lint(fig)))

輸出每張圖一段,第一個字是結果:

    pass:  沒有發現問題
    warn:  只有「需判斷」
    fail:  有「必修」

結束代碼:有任何「必修」為 1,否則 0;腳本本身執行失敗為 2。

列出全部規則:

    python3 chart_lint.py --rules

界線:只讀取圖表物件,不修改圖、不存檔、不連網。只認得 matplotlib
(含 seaborn 等以 matplotlib 為底的套件)。通過只代表沒有違反下列規則,
不代表圖沒有問題 ── 標籤重疊、圖例蓋住資料、字型缺字要靠「看圖自檢」
(SKILL.md §9.2)。

相依:matplotlib + numpy。
"""
import os
import re
import sys
from collections import Counter, namedtuple

import numpy as np
from matplotlib import colors as mcolors
from matplotlib.collections import LineCollection, PathCollection, PolyCollection
from matplotlib.container import BarContainer
from matplotlib.patches import Shadow, Wedge

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import epidemic_palette as ep  # noqa: E402

RED, YELLOW = "red", "yellow"
LEVEL_LABEL = {RED: "必修", YELLOW: "需判斷"}

Finding = namedtuple("Finding", "level rule where message ref")
Mark = namedtuple("Mark", "kind rgb alpha family base npoints label style artist")

# 規範最小字級是資料來源註腳的 10px(SKILL.md §5);matplotlib 以 pt 計,1pt = 4/3 px
MIN_FONT_PT = 7.5
# 相鄰刻度標籤之間至少要留的空隙,以字級的倍數計(0.5 = 半個字寬)。
# 依據:本指引全部範例圖的最小間距都在 1 個字寬以上;實際出過問題的圖是 0.32
MIN_TICK_GAP_EM = 0.5
# 強調色(紅/橙系)占資料元素的比例(SKILL.md §1.3:少量使用,< 20%)
ACCENT_SHARE_WARN = 0.20
ACCENT_SHARE_FAIL = 0.50
# 類別上限(SKILL.md §1.2:最多 6 類;§2 Pattern E 單色色階最多 7 階)
MAX_CATEGORIES = 6
MAX_MONOCHROME = 7

# 規則一覽:(代號, 級別, 檢查什麼)。`chart_lint.py --rules` 會印出這張表。
RULES = [
    ("bar-baseline", RED, "直條圖的數值軸必須包含 0"),
    ("off-palette-color", RED, "資料元素用了色票以外的顏色(色票色淺化後的顏色算色票色)"),
    ("off-palette-colormap", RED, "熱圖/面量圖的色階不是 SEQUENTIAL 或 DIVERGING"),
    ("diverging-white-center", RED, "發散色階的中點是純白"),
    ("accent-as-category", RED, "紅/橙系強調色占資料元素一半以上"),
    ("line-mustard", RED, "折線用了 Mustard 原色(應改用加深版 LINE_COLORS['yellow'])"),
    ("too-many-categories", RED, "圖例中的彩色序列超過 6 類(單色色階超過 7 階)"),
    ("top-right-spines", RED, "上、右邊框沒有移除"),
    ("no-3d", RED, "使用 3D 座標軸"),
    ("pie-too-many-slices", RED, "圓餅圖超過 4 片"),
    ("pie-shadow", RED, "圓餅圖加了陰影"),
    ("date-as-text", RED, "時間軸的日期是文字而不是日期物件"),
    ("no-title", RED, "整張圖沒有標題"),
    ("text-too-small", RED, "有文字小於 7.5pt(規範最小字級 10px)"),
    ("tick-labels-overlap", RED, "座標軸相鄰的刻度標籤重疊,或間距不到半個字寬"),
    ("accent-share", YELLOW, "紅/橙系強調色占資料元素 20% 以上"),
    ("slate-teal-together", YELLOW, "同一個子圖同時用 Slate Blue 與 Teal,且看不出第二個區分方式"),
    ("many-lines", YELLOW, "同一個子圖有超過 7 條彩色實線"),
    ("rainbow-bars", YELLOW, "同一組直條用了 3 種以上色相"),
    ("ranking-not-sorted", YELLOW, "單一序列的橫條圖沒有依數值排序"),
    ("vertical-grid", YELLOW, "直條圖出現垂直格線"),
    ("background", YELLOW, "子圖或整張圖的底色不是白色"),
    ("pie-start-angle", YELLOW, "圓餅圖不是從 12 點鐘方向順時針排列"),
    ("pie-not-sorted", YELLOW, "圓餅圖的切片沒有由大到小排列"),
    ("pie-explode", YELLOW, "圓餅圖的切片被拉開"),
    ("dual-axis", YELLOW, "雙軸圖(規範尚未涵蓋)"),
    ("no-source", YELLOW, "圖上找不到資料來源"),
    ("source-is-filename", YELLOW, "資料來源寫的是檔名,不是真正的來源"),
    ("lint-error", YELLOW, "某條規則無法檢查這張圖(lint 的限制)"),
]


# ============== 色票 ==============

def _rgb255(color):
    r, g, b, _ = mcolors.to_rgba(color)
    return (int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(rgb)


def _flatten(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _flatten(v)
    else:
        for v in value:
            yield from _flatten(v)


def _build_families():
    """色票中每個顏色 → 所屬家族。先登記者優先(強調色優先於語意色)。"""
    fam = {}

    def put(values, name):
        for h in _flatten(values):
            fam.setdefault(_rgb255(h), name)

    put(ep.ACCENT, "accent")
    put(ep.NEUTRAL, "neutral")
    put("#FFFFFF", "neutral")
    put([ep.PRIMARY, ep.PRIMARY_LIGHT, ep.PRIMARY_DARK, ep.PRIMARY_DARKER,
         ep.PRIMARY_SCALE, ep.MONOCHROME], "sage")
    for key, scale in ep.CATEGORICAL_SCALES.items():
        put(scale, key)
    line_family = {"primary": "sage", "blue": "slate", "yellow": "mustard"}
    for key, value in ep.LINE_COLORS.items():
        put(value, line_family.get(key, key))
    put(ep.SEMANTIC, "semantic")
    put(ep.SEQUENTIAL, "sequential")
    put(ep.DIVERGING, "diverging")
    return fam


FAMILIES = _build_families()
_TINT_BASES = [(rgb, name) for rgb, name in FAMILIES.items() if min(rgb) < 250]
MUSTARD_BASE = _rgb255(ep.CATEGORICAL[2])
WHITE = (255, 255, 255)


def classify(rgb):
    """回傳 (家族, 色票基準色);不屬於色票回傳 (None, None)。

    色票色與白色混合後的淺化色(等同在白底上降低不透明度,如 M3 的未完整
    區段)視為該色票色。
    """
    rgb = tuple(rgb)
    if rgb in FAMILIES:
        return FAMILIES[rgb], rgb
    if min(rgb) >= 250:
        return "neutral", WHITE
    dc = np.array([255 - v for v in rgb], dtype=float)
    best = None
    for base, name in _TINT_BASES:
        dp = np.array([255 - v for v in base], dtype=float)
        a = float(dc @ dp) / float(dp @ dp)
        if not 0.03 < a <= 1.0:
            continue
        if np.abs(dc - a * dp).max() <= 2.0 and (best is None or a > best[0]):
            best = (a, name, base)
    return (best[1], best[2]) if best else (None, None)


# ============== 從圖表物件取出資料元素 ==============

def _is_colorbar(ax):
    return ax.get_label() == "<colorbar>" or hasattr(ax, "_colorbar")


def _blank(value):
    return value is None or str(value).strip().lower() in ("", "none")


def _pick(face, edge, linewidth):
    """有填色用填色;沒有填色但有框線用框線色;都沒有回傳 None。"""
    if face is not None and face[3] > 0:
        return face
    if edge is not None and edge[3] > 0 and linewidth:
        return edge
    return None


def _mark(kind, rgba, artist, npoints=0, style=None):
    rgb = _rgb255(rgba)
    family, base = classify(rgb)
    label = artist.get_label() if hasattr(artist, "get_label") else ""
    label = "" if label is None or str(label).startswith("_") else str(label)
    return Mark(kind, rgb, float(rgba[3]), family, base, npoints, label, style, artist)


def collect_marks(ax):
    """子圖中帶顏色的資料元素。以色階映射數值的元素(熱圖等)不在此列。"""
    marks = []
    bar_ids = set()
    for cont in ax.containers:
        if not isinstance(cont, BarContainer):
            continue
        for p in cont.patches:
            bar_ids.add(id(p))
            if not p.get_visible():
                continue
            rgba = _pick(p.get_facecolor(), p.get_edgecolor(), p.get_linewidth())
            if rgba is not None:
                marks.append(_mark("bar", rgba, p))
    for p in ax.patches:
        if id(p) in bar_ids or isinstance(p, Shadow) or not p.get_visible():
            continue
        rgba = _pick(p.get_facecolor(), p.get_edgecolor(), p.get_linewidth())
        if rgba is not None:
            marks.append(_mark("wedge" if isinstance(p, Wedge) else "patch", rgba, p))
    for ln in ax.lines:
        if not ln.get_visible():
            continue
        has_line = not _blank(ln.get_linestyle()) and ln.get_linewidth() > 0
        has_marker = not _blank(ln.get_marker())
        if has_line:
            color = ln.get_color()
        elif has_marker:
            color = ln.get_markerfacecolor()
            if _blank(color):
                color = ln.get_markeredgecolor()
        else:
            continue
        if _blank(color):
            continue
        rgba = list(mcolors.to_rgba(color))
        if ln.get_alpha() is not None:
            rgba[3] = ln.get_alpha()
        if rgba[3] <= 0:
            continue
        style = (ln.get_linestyle() if has_line else "None",
                 str(ln.get_marker()) if has_marker else "None")
        marks.append(_mark("line", rgba, ln, npoints=len(ln.get_xdata()), style=style))
    for coll in ax.collections:
        if not coll.get_visible() or coll.get_array() is not None:
            continue
        rows = [tuple(c) for c in coll.get_facecolor() if c[3] > 0]
        if not rows:
            rows = [tuple(c) for c in coll.get_edgecolor() if c[3] > 0]
        if isinstance(coll, PolyCollection):
            kind = "fill"
        elif isinstance(coll, PathCollection):
            kind = "scatter"
        elif isinstance(coll, LineCollection):
            kind = "segments"
        else:
            kind = "collection"
        for rgba in dict.fromkeys(rows):
            marks.append(_mark(kind, rgba, coll))
    return marks


def _mapped_artists(ax):
    """以色階(colormap)映射數值的元素:熱圖、面量圖、以數值上色的散佈點。"""
    out = [c for c in ax.collections if c.get_visible() and c.get_array() is not None]
    out += [im for im in ax.images if im.get_visible()]
    return out


def _is_series(m):
    """算作「一個資料序列/元素」的標記。參考線(≤ 2 點)、誤差線、背景色塊不算。"""
    if m.kind == "line":
        return m.npoints > 2
    return m.kind in ("bar", "wedge", "fill", "scatter")


def _bar_containers(ax, orientation):
    return [c for c in ax.containers
            if isinstance(c, BarContainer) and len(c.patches)
            and getattr(c, "orientation", "vertical") == orientation]


def _fmt(v):
    return f"{v:,.4g}"


# ============== 子圖層級的規則 ==============

def _rule_axes_3d(ax, marks, where):
    if getattr(ax, "name", "") == "3d":
        yield Finding(RED, "no-3d", where,
                      "這是 3D 座標軸。指引不使用 3D 效果。", "SKILL.md §8")


def _rule_spines(ax, marks, where):
    if not ax.axison or getattr(ax, "name", "") != "rectilinear":
        return
    if len(ax._twinned_axes.get_siblings(ax)) > 1:
        yield Finding(YELLOW, "dual-axis", where,
                      "這是雙軸圖。規範尚未涵蓋雙軸圖;兩軸的比例容易被誤讀,"
                      "若可以請改用 small multiples 或把數值標準化。",
                      "CHANGELOG [planned]")
        return
    shown = [name for name, zh in (("top", "上"), ("right", "右"))
             if ax.spines[name].get_visible()]
    if shown:
        zh = "、".join({"top": "上", "right": "右"}[s] for s in shown)
        yield Finding(RED, "top-right-spines", where,
                      f"{zh}邊框沒有移除。先呼叫 apply_style(),或 "
                      f"ax.spines[['top', 'right']].set_visible(False)。",
                      "SKILL.md §8")


def _rule_bar_baseline(ax, marks, where):
    for orientation, get_lim, get_scale, axis_zh in (
            ("vertical", ax.get_ylim, ax.get_yscale, "Y"),
            ("horizontal", ax.get_xlim, ax.get_xscale, "X")):
        conts = _bar_containers(ax, orientation)
        if not conts or get_scale() != "linear":
            continue
        touches_zero = False
        for c in conts:
            for p in c.patches:
                if orientation == "vertical":
                    a, b = p.get_y(), p.get_y() + p.get_height()
                else:
                    a, b = p.get_x(), p.get_x() + p.get_width()
                if abs(a) < 1e-9 or abs(b) < 1e-9:
                    touches_zero = True
        if not touches_zero:
            continue  # 浮動長條(區間圖),沒有零基線可言
        lo, hi = sorted(get_lim())
        tol = 1e-9 * max(abs(hi - lo), 1.0)
        if lo > tol or hi < -tol:
            yield Finding(RED, "bar-baseline", where,
                          f"直條圖的 {axis_zh} 軸範圍是 {_fmt(lo)} 到 {_fmt(hi)},沒有包含 0。"
                          f"直條的長度代表數值,截斷座標軸會放大差異。",
                          "SKILL.md §4.4")


def _rule_off_palette(ax, marks, where):
    bad = Counter(_hex(m.rgb) for m in marks if m.family is None)
    if bad:
        listed = "、".join(f"{h}({n} 個元素)" for h, n in bad.most_common(6))
        more = f" 等 {len(bad)} 種" if len(bad) > 6 else ""
        yield Finding(RED, "off-palette-color", where,
                      f"用了色票以外的顏色:{listed}{more}。請改用 epidemic_palette 的常數。",
                      "SKILL.md §1")


def _rule_colormap(ax, marks, where):
    for art in _mapped_artists(ax):
        cmap = art.get_cmap()
        lo, mid, hi = (_rgb255(cmap(v)) for v in (0.0, 0.5, 1.0))
        fam_lo, _ = classify(lo)
        fam_hi, _ = classify(hi)
        if fam_lo is None or fam_hi is None:
            yield Finding(RED, "off-palette-colormap", where,
                          f"色階「{cmap.name}」的兩端是 {_hex(lo)} 與 {_hex(hi)},不是指引的色階。"
                          f"請用 SEQUENTIAL 或 DIVERGING 建立色階。",
                          "SKILL.md §1.6")
        elif min(mid) >= 253 and min(lo) < 240 and min(hi) < 240:
            yield Finding(RED, "diverging-white-center", where,
                          f"色階「{cmap.name}」的中點是純白。零值的格子會看起來像「沒有資料」,"
                          f"請用 DIVERGING(中點 {ep.DIVERGING[len(ep.DIVERGING) // 2]})。",
                          "SKILL.md §1.6")


def _rule_accent(ax, marks, where):
    series = [m for m in marks if _is_series(m)]
    if not series:
        return
    n_accent = sum(1 for m in series if m.family == "accent")
    share = n_accent / len(series)
    if share >= ACCENT_SHARE_FAIL:
        yield Finding(RED, "accent-as-category", where,
                      f"{len(series)} 個資料元素中有 {n_accent} 個用紅/橙系強調色({share:.0%})。"
                      f"強調色只用於警示,不可當作一般類別色或整個序列的顏色。",
                      "SKILL.md §1.3")
    elif share >= ACCENT_SHARE_WARN:
        yield Finding(YELLOW, "accent-share", where,
                      f"{len(series)} 個資料元素中有 {n_accent} 個用紅/橙系強調色({share:.0%});"
                      f"規範建議低於 20%。若不是每一個都需要警示,請改回一般配色。",
                      "SKILL.md §1.3")


def _rule_line_mustard(ax, marks, where):
    n = sum(1 for m in marks
            if m.kind == "line" and m.npoints > 2 and m.rgb == MUSTARD_BASE)
    if n:
        yield Finding(RED, "line-mustard", where,
                      f"{n} 條折線用了 Mustard {_hex(MUSTARD_BASE)}(對白底對比僅 2.45)。"
                      f"折線請改用 LINE_COLORS['yellow']({ep.LINE_COLORS['yellow']})。",
                      "SKILL.md §4.2")


def _rule_categories(ax, marks, where):
    colored = [m for m in marks
               if _is_series(m) and m.family not in ("neutral", "accent")]
    labelled = {}
    for m in colored:
        if m.label and m.kind != "wedge":
            labelled.setdefault(m.label, m)
    n = len(labelled)
    all_sage = all(m.family == "sage" for m in labelled.values())
    if n > MAX_MONOCHROME or (n > MAX_CATEGORIES and not all_sage):
        yield Finding(RED, "too-many-categories", where,
                      f"圖例中有 {n} 個彩色序列,超過 6 類(單色色階最多 7 階)。"
                      f"請合併為「其他」、把非焦點改為中性灰,或改用 small multiples(§4.7)。",
                      "SKILL.md §1.2")
        return
    solid = [m for m in colored
             if m.kind == "line" and m.style and m.style[0] in ("-", "solid")]
    if len(solid) > MAX_MONOCHROME:
        yield Finding(YELLOW, "many-lines", where,
                      f"同一個子圖有 {len(solid)} 條彩色實線。若類別超過 6 類,"
                      f"請合併為「其他」、把非焦點改為中性灰,或改用 small multiples(§4.7)。",
                      "SKILL.md §1.2")


def _rule_slate_teal(ax, marks, where):
    slate = [m for m in marks if _is_series(m) and m.family == "slate"]
    teal = [m for m in marks if _is_series(m) and m.family == "teal"]
    if not slate or not teal:
        return
    both = slate + teal
    if all(m.kind == "line" for m in both):
        if not ({m.style for m in slate} & {m.style for m in teal}):
            return  # 線型或標記形狀已經不同
    yield Finding(YELLOW, "slate-teal-together", where,
                  "同一個子圖同時用了 Slate Blue 與 Teal。這兩色在紅綠色盲下幾乎相同,"
                  "若還沒有第二個區分方式(標記形狀、線型、花紋或直接標籤),請加上。",
                  "SKILL.md §6")


def _rule_rainbow_bars(ax, marks, where):
    by_patch = {id(m.artist): m for m in marks if m.kind == "bar"}
    for cont in ax.containers:
        if not isinstance(cont, BarContainer) or len(cont.patches) < 3:
            continue
        fams = {by_patch[id(p)].family for p in cont.patches if id(p) in by_patch}
        fams -= {None, "neutral"}
        if len(fams) >= 3:
            yield Finding(YELLOW, "rainbow-bars", where,
                          f"同一組直條用了 {len(fams)} 種色相。若顏色沒有對應到資料的意義,"
                          f"請改為單色,或用主色凸顯焦點、其餘用中性灰(Pattern A)。",
                          "SKILL.md §8")


def _rule_vertical_grid(ax, marks, where):
    if not ax.axison or not _bar_containers(ax, "vertical"):
        return
    if any(g.get_visible() for g in ax.xaxis.get_gridlines()):
        yield Finding(YELLOW, "vertical-grid", where,
                      "直條圖出現垂直格線。預設只用水平格線;若沒有特別理由請關掉 "
                      "(ax.grid(False, axis='x'))。",
                      "SKILL.md §4.1.5")


def _rule_background(ax, marks, where):
    rgba = ax.get_facecolor()
    if ax.axison and rgba[3] > 0 and min(_rgb255(rgba)) < 250:
        yield Finding(YELLOW, "background", where,
                      f"子圖背景是 {_hex(_rgb255(rgba))},不是白色。色票的對比是以白底驗證的。",
                      "SKILL.md §6")


def _rule_ranking_sorted(ax, marks, where):
    conts = [c for c in ax.containers if isinstance(c, BarContainer) and len(c.patches)]
    if len(conts) != 1 or getattr(conts[0], "orientation", "vertical") != "horizontal":
        return
    bars = sorted(conts[0].patches, key=lambda p: p.get_y())
    widths = [p.get_width() for p in bars]
    if len(widths) < 4 or min(widths) < 0:
        return
    diffs = np.diff(widths)
    if not (np.all(diffs >= 0) or np.all(diffs <= 0)):
        yield Finding(YELLOW, "ranking-not-sorted", where,
                      "橫條圖沒有依數值排序。若是比較類別(縣市、部門)請由大到小排;"
                      "若類別本身有順序(年齡層、時間)可以忽略。",
                      "references/01-bar-chart.md 規則 4")


def _rule_date_text(ax, marks, where):
    pattern = re.compile(r"^(\d{4}[-/.]\d{1,2}([-/.]\d{1,2})?|\d{1,2}/\d{1,2})$")
    for axis, zh in ((ax.xaxis, "X"), (ax.yaxis, "Y")):
        mapping = getattr(getattr(axis, "units", None), "_mapping", None)
        if not mapping or len(mapping) < 3:
            continue
        labels = [str(k).strip() for k in mapping]
        hits = [s for s in labels if pattern.match(s)]
        if len(hits) >= 0.8 * len(labels):
            yield Finding(RED, "date-as-text", where,
                          f"{zh} 軸的日期是文字(例如「{hits[0]}」),會被當成等距的類別,"
                          f"缺日與間隔都看不出來。請改用 datetime.date 物件。",
                          "SKILL.md §4.1.7")


def _rule_pie(ax, marks, where):
    wedges = [p for p in ax.patches if isinstance(p, Wedge) and p.get_visible()]
    if not wedges:
        return
    if any(isinstance(p, Shadow) for p in ax.patches):
        yield Finding(RED, "pie-shadow", where,
                      "圓餅圖加了陰影。指引不使用 3D、漸層或陰影效果。", "SKILL.md §4.5")
    if len(wedges) > 4:
        yield Finding(RED, "pie-too-many-slices", where,
                      f"圓餅圖有 {len(wedges)} 片。圓餅圖只用於 2–4 類,"
                      f"超過請改用排序橫條圖或 100% 堆疊橫條。",
                      "SKILL.md §4.5")
    centers = {(round(p.center[0], 6), round(p.center[1], 6)) for p in wedges}
    if len(centers) > 1:
        yield Finding(YELLOW, "pie-explode", where,
                      "圓餅圖的切片被拉開(explode)。若沒有特別理由請取消。",
                      "references/05-pie-chart.md")
    starts_at_12 = abs((wedges[0].theta2 - 90.0) % 360.0) < 0.5 \
        or abs((wedges[0].theta2 - 90.0) % 360.0 - 360.0) < 0.5
    clockwise = all(abs(((wedges[i].theta1 - wedges[i + 1].theta2) + 180) % 360 - 180) < 0.5
                    for i in range(len(wedges) - 1))
    if not (starts_at_12 and clockwise):
        yield Finding(YELLOW, "pie-start-angle", where,
                      "圓餅圖不是從 12 點鐘方向順時針排列。"
                      "請用 startangle=90, counterclock=False。",
                      "SKILL.md §4.5")
    sizes = [(p.theta2 - p.theta1) % 360.0 or 360.0 for p in wedges]
    if any(sizes[i] < sizes[i + 1] - 1e-6 for i in range(len(sizes) - 1)):
        yield Finding(YELLOW, "pie-not-sorted", where,
                      "圓餅圖的切片沒有由大到小排列。若最後一片是「其他」可以忽略。",
                      "SKILL.md §4.5")


AXES_RULES = [
    _rule_axes_3d, _rule_spines, _rule_bar_baseline, _rule_off_palette,
    _rule_colormap, _rule_accent, _rule_line_mustard, _rule_categories,
    _rule_slate_teal, _rule_rainbow_bars, _rule_vertical_grid, _rule_background,
    _rule_ranking_sorted, _rule_date_text, _rule_pie,
]


# ============== 整張圖層級的規則 ==============

def _axes_titles(ax):
    return [ax.get_title(loc=loc).strip() for loc in ("left", "center", "right")
            if ax.get_title(loc=loc).strip()]


def _suptitle(fig):
    st = getattr(fig, "_suptitle", None)
    return st.get_text().strip() if st is not None else ""


def _all_texts(fig, axes):
    """(說明, Text 物件):所有會被畫出來、有內容的文字。刻度文字另外處理。"""
    out = []
    st = getattr(fig, "_suptitle", None)
    if st is not None:
        out.append(("總標題", st))
    out += [("圖上文字", t) for t in fig.texts if t is not st]
    for ax in fig.axes:
        out += [("標題", t) for t in (ax.title, ax._left_title, ax._right_title)]
        out += [("軸標題", ax.xaxis.label), ("軸標題", ax.yaxis.label)]
        out += [("標註文字", t) for t in ax.texts]
        legend = ax.get_legend()
        if legend is not None:
            out += [("圖例", t) for t in legend.get_texts()]
            out.append(("圖例標題", legend.get_title()))
    return [(what, t) for what, t in out if t.get_visible() and t.get_text().strip()]


def _rule_title(fig, axes, texts):
    if not _suptitle(fig) and not any(_axes_titles(ax) for ax in axes):
        yield Finding(RED, "no-title", "整張圖",
                      "圖表沒有標題。請加上說明這張圖回答什麼問題的標題。", "SKILL.md §9")


_SOURCE_WORD = re.compile(r"來源|出處|source", re.I)
_FILE_NAME = re.compile(
    r"[\w\-.]+\.(csv|tsv|txt|xlsx?|xlsm|ods|json|parquet|feather|sav|dta|rds|rdata|sqlite|db)\b",
    re.I)


def _rule_source(fig, axes, texts):
    sources = [t.get_text() for _, t in texts if _SOURCE_WORD.search(t.get_text())]
    if not sources:
        yield Finding(YELLOW, "no-source", "整張圖",
                      "圖上找不到資料來源(含「來源」或 Source 的文字)。"
                      "對外或進報告的圖請在底部標示資料來源。"
                      "不知道來源時不要填檔名、也不要自行編寫:先不標,交付時詢問使用者。",
                      "SKILL.md §9.1")
        return
    for text in sources:
        hit = _FILE_NAME.search(text)
        if hit:
            yield Finding(YELLOW, "source-is-filename", "整張圖",
                          f"資料來源寫的是檔名「{hit.group(0)}」。檔名不是資料來源;"
                          f"知道真正的來源就改寫,不知道就拿掉這行,交付時詢問使用者。",
                          "SKILL.md §9.1")
            return


def _rule_small_text(fig, axes, texts):
    small = [(what, t.get_text().strip(), t.get_fontsize())
             for what, t in texts if t.get_fontsize() < MIN_FONT_PT - 1e-9]
    for ax in fig.axes:
        if not ax.axison:
            continue
        for axis, zh in ((ax.xaxis, "X"), (ax.yaxis, "Y")):
            if not axis.get_visible():
                continue
            labels = [t for t in axis.get_ticklabels() if t.get_visible()]
            if labels and len(axis.get_ticklocs()):
                size = min(t.get_fontsize() for t in labels)
                if size < MIN_FONT_PT - 1e-9:
                    small.append((f"{zh} 軸刻度", "", size))
    if small:
        smallest = min(s for _, _, s in small)
        what, text, _ = small[0]
        sample = f"{what}「{text[:16]}」" if text else what
        yield Finding(RED, "text-too-small", "整張圖",
                      f"有 {len(small)} 處文字小於 {MIN_FONT_PT:g}pt(最小 {smallest:g}pt,例如{sample})。"
                      f"規範最小字級是 10px,約 {MIN_FONT_PT:g}pt。",
                      "SKILL.md §5")


def _tick_label_boxes(axis, renderer, horizontal):
    """這條軸上實際會畫出來的刻度標籤:(沿軸方向的起點, 終點, 文字, 字級 px)"""
    ax = axis.axes
    box = ax.get_window_extent(renderer)
    lo, hi = (box.x0, box.x1) if horizontal else (box.y0, box.y1)
    out = []
    for tick in list(axis.get_major_ticks()) + list(axis.get_minor_ticks()):
        for label in (tick.label1, tick.label2):
            text = label.get_text().strip()
            if not (label.get_visible() and text):
                continue
            if label.get_rotation() % 90:      # 斜放的標籤無法用外框判斷
                return []
            ext = label.get_window_extent(renderer)
            a, b = (ext.x0, ext.x1) if horizontal else (ext.y0, ext.y1)
            if (a + b) / 2 < lo - 1 or (a + b) / 2 > hi + 1:   # 刻度在顯示範圍外
                continue
            out.append((a, b, text.replace("\n", " "),
                        label.get_fontsize() * ax.figure.dpi / 72))
    return sorted(out)


def _rule_tick_overlap(fig, axes, texts):
    if hasattr(fig, "draw_without_rendering"):
        fig.draw_without_rendering()           # 排版後才有刻度標籤的實際位置
    else:
        fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    total = len(axes)
    for i, ax in enumerate(axes):
        if not ax.axison or getattr(ax, "name", "") != "rectilinear":
            continue
        for axis, zh, horizontal in ((ax.xaxis, "X", True), (ax.yaxis, "Y", False)):
            if not axis.get_visible():
                continue
            boxes = _tick_label_boxes(axis, renderer, horizontal)
            hits = [(prev, cur) for prev, cur in zip(boxes, boxes[1:])
                    if cur[0] - prev[1] < MIN_TICK_GAP_EM * min(prev[3], cur[3])]
            if not hits:
                continue
            overlapped = sum(1 for prev, cur in hits if cur[0] < prev[1])
            prev, cur = min(hits, key=lambda h: h[1][0] - h[0][1])   # 最擠的一對
            kind = (f"其中 {overlapped} 處互相重疊" if overlapped
                    else "沒有重疊,但間距不到半個字寬,縮小顯示時會連在一起")
            yield Finding(RED, "tick-labels-overlap", _where(ax, i, total),
                          f"{zh} 軸有 {len(hits)} 處相鄰的刻度標籤擠在一起({kind}),"
                          f"例如「{prev[2]}」與「{cur[2]}」。"
                          f"請減少標示的刻度(例如每季或每隔幾期標一次)、縮短標籤文字,"
                          f"或加大圖{'寬' if horizontal else '高'}。",
                          "SKILL.md §9.2")


def _rule_figure_background(fig, axes, texts):
    rgba = fig.get_facecolor()
    if rgba[3] > 0 and min(_rgb255(rgba)) < 250:
        yield Finding(YELLOW, "background", "整張圖",
                      f"圖的底色是 {_hex(_rgb255(rgba))},不是白色。色票的對比是以白底驗證的。",
                      "SKILL.md §6")


FIGURE_RULES = [_rule_title, _rule_source, _rule_small_text, _rule_tick_overlap,
                _rule_figure_background]


# ============== 對外介面 ==============

def _where(ax, index, total):
    titles = _axes_titles(ax)
    name = f"「{titles[0][:20]}」" if titles else ""
    return f"圖表{name}" if total == 1 else f"子圖 {index + 1}{name}"


def _lint_error(where, what, exc):
    """lint 本身遇到沒見過的圖表物件:回報成一項「需判斷」,不中斷畫圖。"""
    return Finding(YELLOW, "lint-error", where,
                   f"{what}無法檢查這張圖({type(exc).__name__}: {exc})。"
                   f"這是 lint 的限制,不是圖的問題;這一項請自行對照規範。",
                   "chart_lint.py")


def _run(rule, where, *args):
    try:
        return list(rule(*args))
    except Exception as exc:  # noqa: BLE001
        name = rule.__name__.replace("_rule_", "").replace("_", "-")
        return [_lint_error(where, f"規則 {name} ", exc)]


def lint_axes(ax, where="子圖"):
    """檢查一個子圖,回傳 Finding 列表。"""
    if getattr(ax, "name", "") == "3d":
        return _run(_rule_axes_3d, where, ax, [], where)  # 其餘規則不適用於 3D
    try:
        marks = collect_marks(ax)
    except Exception as exc:  # noqa: BLE001
        return [_lint_error(where, "", exc)]
    findings = []
    for rule in AXES_RULES:
        findings.extend(_run(rule, where, ax, marks, where))
    return findings


def lint(fig):
    """檢查整張圖(所有子圖 + 整張圖層級的規則),回傳 Finding 列表,必修在前。"""
    axes = [ax for ax in fig.axes if ax.get_visible() and not _is_colorbar(ax)]
    findings = []
    try:
        texts = _all_texts(fig, axes)
    except Exception as exc:  # noqa: BLE001
        texts = []
        findings.append(_lint_error("整張圖", "文字相關的規則", exc))
    for rule in FIGURE_RULES:
        findings.extend(_run(rule, "整張圖", fig, axes, texts))
    for i, ax in enumerate(axes):
        findings.extend(lint_axes(ax, _where(ax, i, len(axes))))
    return sorted(findings, key=lambda f: f.level != RED)


def status(findings):
    if any(f.level == RED for f in findings):
        return "fail"
    return "warn" if findings else "pass"


def format_report(findings, name=""):
    """把 lint() 的結果排成給人與 agent 讀的文字。第一個字是 pass / warn / fail。"""
    n_red = sum(1 for f in findings if f.level == RED)
    n_yellow = len(findings) - n_red
    tail = f" ── {name}" if name else ""
    if not findings:
        return f"pass: 沒有發現問題{tail}"
    parts = []
    if n_red:
        parts.append(f"{n_red} 項必修")
    if n_yellow:
        parts.append(f"{n_yellow} 項需判斷")
    lines = [f"{status(findings)}: {'、'.join(parts)}{tail}"]
    for f in findings:
        lines.append(f"  [{LEVEL_LABEL[f.level]}] {f.rule} · {f.where}")
        lines.append(f"      {f.message}({f.ref})")
    return "\n".join(lines)


# ============== 命令列:執行一支腳本,檢查它存的每張圖 ==============

def lint_script(path, argv=()):
    """執行 path,回傳 [(圖檔名, findings), ...]。腳本的例外會原樣拋出。"""
    import runpy
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    from matplotlib.figure import Figure

    results = []
    linted = []  # 保留參照,避免圖被關閉後 id 重複使用
    original = Figure.savefig

    def savefig(self, fname, *args, **kwargs):
        name = fname if isinstance(fname, (str, os.PathLike)) else "<stream>"
        results.append((os.fspath(name), lint(self)))
        linted.append(self)
        return original(self, fname, *args, **kwargs)

    old_argv, old_path = sys.argv[:], sys.path[:]
    Figure.savefig = savefig
    sys.argv = [path, *argv]
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    try:
        try:
            runpy.run_path(path, run_name="__main__")
        except SystemExit:
            pass
        for num in plt.get_fignums():
            fig = plt.figure(num)
            if not any(fig is f for f in linted):
                results.append((f"<未存檔的圖 {num}>", lint(fig)))
    finally:
        Figure.savefig = original
        sys.argv, sys.path[:] = old_argv, old_path
    return results


def format_rules():
    lines = [f"共 {len(RULES)} 條規則:"]
    for level in (RED, YELLOW):
        lines.append(f"\n[{LEVEL_LABEL[level]}]")
        lines += [f"  {rule:<24} {text}" for rule, lv, text in RULES if lv == level]
    return "\n".join(lines)


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if len(argv) >= 2 else 2
    if argv[1] == "--rules":
        print(format_rules())
        return 0
    path = argv[1]
    if not os.path.isfile(path):
        print(f"failed: 找不到腳本 {path}")
        return 2
    try:
        results = lint_script(path, argv[2:])
    except Exception as exc:  # 腳本本身出錯:回報後交還給使用者
        print(f"failed: 腳本執行失敗({type(exc).__name__}: {exc}),沒有檢查任何圖")
        return 2
    if not results:
        print("failed: 腳本沒有存任何圖,也沒有留下開著的圖,沒有東西可檢查")
        return 2
    for name, findings in results:
        print(format_report(findings, name))
    n_fail = sum(1 for _, f in results if status(f) == "fail")
    print(f"\n共 {len(results)} 張圖,{n_fail} 張有必修項目。"
          f"lint 只檢查量得出來的規則;接著請打開圖檔看圖自檢(SKILL.md §9.2)。")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
