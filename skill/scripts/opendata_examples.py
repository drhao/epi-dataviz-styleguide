"""
opendata_examples.py
真實資料範例:直接連線讀取疾管署開放資料 + 本指引繪圖

執行方式(需要網路):
    python opendata_examples.py

資料不放在本 repo。腳本執行時:
  1. 向開放資料目錄(https://data.cdc.gov.tw,CKAN)的 package_show API
     查出資料集的 CSV 網址
  2. 從該網址串流讀取並即時彙總,不存檔
所以每次執行都是當下的最新資料,圖會隨資料更新而改變;assets/examples/opendata/
裡的 PNG 是某一次執行的結果,圖底標有資料更新日期。

注意:
- 這些主機不接受部分境外網路的連線,連不上時腳本會說明並結束(結束代碼 2)
- 目錄沒有逐列查詢的資料 API(datastore 未開啟),所以是讀整個 CSV 再彙總;
  4 個檔案共約 20 MB
- 只用標準函式庫 + matplotlib + numpy
- 這裡的數字是真實監測統計;assets/sample-data/ 的範例資料則全部是虛構的

真實資料會遇到、而虛構資料不會遇到的事,這 7 張圖各示範一部分:
資料來源寫到查得到原始檔、標明日期基準、週資料換算成週起始日、
春節造成的斷點要標註、當月未結束的資料用 M3 標示。
"""
import csv
import io
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import date, timedelta, timezone
from email.utils import parsedate_to_datetime

import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch

from epidemic_palette import (
    PRIMARY, PRIMARY_LIGHT, PRIMARY_DARK,
    CATEGORICAL, NEUTRAL, SEQUENTIAL,
    apply_style, mark_incomplete, split_incomplete,
)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "..", "assets", "examples", "opendata")

CATALOG_API = "https://data.cdc.gov.tw/api/3/action/package_show?id="
DATA_HOST = "od.cdc.gov.tw"
TAIPEI = timezone(timedelta(hours=8))

# 資料集代號(目錄的 name)→ 目錄查不到時使用的已知網址
DATASETS = {
    "hi-outpatient-emergency-visit-influenza-like-illness":
        "https://od.cdc.gov.tw/eic/NHI_Influenza_like_illness.csv",
    "hi-outpatient-emergency-visit-enteroviral-infection":
        "https://od.cdc.gov.tw/eic/NHI_EnteroviralInfection.csv",
    "aagstable-dengue":
        "https://od.cdc.gov.tw/eic/Age_County_Gender_061.csv",
    "aagstable-weekly-dengue":
        "https://od.cdc.gov.tw/eic/Weekly_Age_County_Gender_061.csv",
}

SIX_CITIES = ["台北市", "新北市", "桃園市", "台中市", "台南市", "高雄市"]
OUTBREAK_YEAR = 2023      # 登革熱本土疫情範例年

# 農曆春節初一。春節週診所休診,門診總人次驟降,就診占比會出現尖峰
LUNAR_NEW_YEAR = {
    2023: date(2023, 1, 22), 2024: date(2024, 2, 10), 2025: date(2025, 1, 29),
    2026: date(2026, 2, 17), 2027: date(2027, 2, 6), 2028: date(2028, 1, 26),
}


# ============== 連線讀取 ==============

class DataUnavailable(Exception):
    pass


def _open(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "epidemic-dataviz-examples"})
    return urllib.request.urlopen(req, timeout=timeout)


def resolve_csv_url(dataset):
    """向目錄 API 查資料集的 CSV 網址;查不到或網址不在資料主機上時用已知網址"""
    try:
        with _open(CATALOG_API + urllib.parse.quote(dataset), timeout=30) as resp:
            meta = json.load(resp)
        for res in meta["result"]["resources"]:
            url = res.get("url") or ""
            if (res.get("format") or "").upper() == "CSV" and \
                    urllib.parse.urlparse(url).hostname == DATA_HOST:
                return url
    except (OSError, ValueError, KeyError):
        pass
    return DATASETS[dataset]


def stream_rows(dataset):
    """逐列讀取資料集的 CSV(不存檔)。回傳 (列的產生器, 檔案更新日期)"""
    url = resolve_csv_url(dataset)
    try:
        resp = _open(url)
    except (urllib.error.URLError, OSError) as e:
        raise DataUnavailable(f"連不上 {url}（{e}）") from e
    stamp = resp.headers.get("Last-Modified")
    updated = (parsedate_to_datetime(stamp).astimezone(TAIPEI).date()
               if stamp else date.today())

    def rows():
        with resp:
            text = io.TextIOWrapper(resp, encoding="utf-8-sig", newline="")
            yield from csv.DictReader(text)
    print(f"  讀取 {dataset}（更新於 {updated}）")
    return rows(), updated


def epi_week_start(year, week):
    """疾管署流行病學週的第一天(週日)。2010 年起的算法:第 1 週是包含 1 月 4 日的那一週。

    不是 ISO 週,不要用 isocalendar()。此算法與官方年週對照表
    (https://nidss.cdc.gov.tw/config/DIM_CAL.csv)2010–2027 年逐週比對一致;
    2009 年以前是另一套算法,不適用。
    """
    if year < 2010:
        raise ValueError("2009 年以前的週別算法不同")
    jan4 = date(year, 1, 4)
    return jan4 - timedelta(days=(jan4.weekday() + 1) % 7) + timedelta(weeks=week - 1)


def load_nhi(dataset, value_col):
    """健保門診:全國與六都每週的 [症候群人次, 總人次]"""
    nation = defaultdict(lambda: [0, 0])
    city = defaultdict(lambda: [0, 0])
    rows, updated = stream_rows(dataset)
    for r in rows:
        if r["就診類別"] != "門診":      # 門診不含急診;住院另計
            continue
        key = (int(r["年"]), int(r["週"]))
        v, t = int(r[value_col]), int(r["健保就診總人次"])
        nation[key][0] += v
        nation[key][1] += t
        if r["縣市"] in SIX_CITIES:
            city[key + (r["縣市"],)][0] += v
            city[key + (r["縣市"],)][1] += t
    return nation, city, updated


def load_dengue_weekly(year):
    """某年每週本土病例(依發病日)。確定病例表沒有 0 的列,這裡補 0"""
    cases = Counter()
    rows, updated = stream_rows("aagstable-weekly-dengue")
    for r in rows:
        if int(r["發病年份"]) == year and r["是否為境外移入"] == "0":
            cases[int(r["發病週別"])] += int(r["確定病例數"])
    weeks = list(range(1, max(cases) + 1)) if cases else []
    return weeks, [cases[w] for w in weeks], updated


def load_dengue_monthly(year):
    """月表(依發病日,日曆年):某年本土病例的縣市與年齡性別分布、境外移入每月病例"""
    by_city, imported = Counter(), Counter()
    by_age = defaultdict(lambda: {"M": 0, "F": 0})
    rows, updated = stream_rows("aagstable-dengue")
    for r in rows:
        y, m, n = int(r["發病年份"]), int(r["發病月份"]), int(r["確定病例數"])
        if r["是否為境外移入"] == "1":
            imported[(y, m)] += n
            continue
        if y != year:
            continue
        by_city[r["縣市"].replace("(舊)", "")] += n     # 合併前的舊縣市名併入現行名稱
        age = "0~4" if r["年齡層"] in {"0", "1", "2", "3", "4"} else r["年齡層"]
        if r["性別"] in ("M", "F"):
            by_age[age][r["性別"]] += n
    return by_city, by_age, imported, updated


# ============== 繪圖共用 ==============

def rate(pair):
    """症候群就診人次 ÷ 健保就診總人次 × 1000(遇連假時比人次穩定)"""
    return pair[0] / pair[1] * 1000 if pair[1] else float("nan")


def add_source(fig, dataset_title, basis, updated):
    """圖底的資料來源:發布機關與資料集一行,日期基準與資料更新日期一行。

    真實資料的來源要寫到讀者查得到原始檔的程度;檔名不是資料來源。
    """
    fig.text(0.01, 0.005,
             f"資料來源：衛生福利部疾病管制署開放資料「{dataset_title}」\n"
             f"{basis}｜資料更新於 {updated:%Y/%m/%d}，近期數字仍會回補修正",
             ha="left", va="bottom", fontsize=8.5, color=NEUTRAL["600"],
             linespacing=1.5)


def save(fig, name):
    fig.tight_layout(rect=(0, 0.075, 1, 1))
    fig.savefig(os.path.join(OUT_DIR, f"{name}.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  ✓ {name}.png")


WEEK_TICKS = [1, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50]


# ============== 範例 1:同期比較折線(類流感門診就診占比)==============
def example_ili_year_over_year(ili, updated):
    """焦點年用主色加深,前三年退成中性灰;線末直接標年份;春節週要標註"""
    print("[1] 類流感門診就診占比:今年與前三年同期")
    focus = max(y for y, _ in ili)
    fig, ax = plt.subplots(figsize=(9.5, 5))
    ends = []
    for y in range(focus - 3, focus + 1):
        weeks = sorted(w for yy, w in ili if yy == y)
        vals = [rate(ili[(y, w)]) for w in weeks]
        is_focus = (y == focus)
        ax.plot(weeks, vals,
                color=PRIMARY_DARK if is_focus else NEUTRAL["400"],
                linewidth=2.5 if is_focus else 1.5, zorder=3 if is_focus else 2)
        ends.append((y, weeks[-1], vals[-1], is_focus))
        if is_focus and y in LUNAR_NEW_YEAR:
            lny = LUNAR_NEW_YEAR[y]
            wk = next((w for w in weeks
                       if epi_week_start(y, w) <= lny < epi_week_start(y, w) + timedelta(days=7)), None)
            if wk:
                ax.annotate("春節週：診所休診，門診總人次\n驟降，占比因而偏高",
                            (wk, vals[weeks.index(wk)]), xytext=(10, 0),
                            textcoords="offset points", ha="left", va="top",
                            fontsize=9, color=NEUTRAL["700"], linespacing=1.4)
    ax.set_ylim(0, None)

    # 線末標籤:由高到低排,彼此太近時往下推開
    gap = ax.get_ylim()[1] * 0.055
    placed = []
    for y, wk, val, is_focus in sorted(ends, key=lambda e: -e[2]):
        pos = min(val, placed[-1] - gap) if placed else val
        placed.append(pos)
        ax.text(54.2, pos, str(y), va="center", ha="left",
                fontsize=10.5 if is_focus else 9.5,
                fontweight="bold" if is_focus else "normal",
                color=PRIMARY_DARK if is_focus else NEUTRAL["600"])
        if is_focus:
            ax.plot([wk], [val], marker="o", markersize=6, color=PRIMARY_DARK, zorder=4)
            if wk < 52:
                ax.plot([wk + 0.6, 53.8], [val, pos], color=PRIMARY_DARK,
                        linewidth=0.8, linestyle=(0, (2, 2)))
    ax.set_xlim(1, 57)
    ax.set_xticks(WEEK_TICKS)
    ax.set_xticklabels([f"第 {w} 週" for w in WEEK_TICKS])
    ax.set_ylabel("每千門診人次")
    ax.set_title(f"類流感門診就診占比：{focus} 年與前三年同期", loc="left")
    add_source(fig, "健保門診及住院就診人次統計－類流感", "門診，全國，依就診週別", updated)
    save(fig, "od-01-ili-year-over-year")


# ============== 範例 2:小倍數圖(六都類流感門診就診占比)==============
def example_ili_six_cities(ili_city, updated):
    """M2:共用 X / Y 軸;六個 panel 沒有焦點,全部用同一色"""
    print("[2] 六都類流感門診就診占比(small multiples)")
    year = max(k[0] for k in ili_city)
    fig, axes = plt.subplots(2, 3, figsize=(11, 5.8), sharex=True, sharey=True)
    for ax, city in zip(axes.flat, SIX_CITIES):
        weeks = sorted(w for y, w, c in ili_city if y == year and c == city)
        x = [epi_week_start(year, w) for w in weeks]
        vals = [rate(ili_city[(year, w, city)]) for w in weeks]
        ax.plot(x, vals, color=PRIMARY_DARK, linewidth=2)
        ax.fill_between(x, 0, vals, color=PRIMARY, alpha=0.12)
        ax.set_title(city, loc="left", fontsize=10.5, color=NEUTRAL["700"])
        ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10]))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%-m月"))
    axes[0, 0].set_ylim(0, None)
    note = "；2 月的尖峰是春節週" if year in LUNAR_NEW_YEAR else ""
    fig.suptitle(f"六都類流感門診就診占比（{year} 年，每千門診人次）",
                 x=0.012, y=0.99, ha="left", fontsize=13, fontweight=600)
    add_source(fig, "健保門診及住院就診人次統計－類流感",
               f"門診，依就診週別，橫軸為週起始日{note}", updated)
    fig.tight_layout(rect=(0, 0.075, 1, 0.985))
    fig.savefig(os.path.join(OUT_DIR, "od-02-ili-six-cities.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("  ✓ od-02-ili-six-cities.png")


# ============== 範例 3:熱力圖(腸病毒門診就診占比,年 × 週)==============
def example_enterovirus_heatmap(ev, updated):
    """序列色階;沒有資料的格子用 Neutral 300,不可留白"""
    print("[3] 腸病毒門診就診占比:年 × 週熱力圖")
    years = sorted({y for y, _ in ev})
    grid = np.full((len(years), 53), np.nan)
    for (y, w), pair in ev.items():
        grid[years.index(y), w - 1] = rate(pair)

    cmap = LinearSegmentedColormap.from_list("epi_seq", SEQUENTIAL, N=256)
    cmap.set_bad(NEUTRAL["300"])

    fig, ax = plt.subplots(figsize=(11, 5))
    im = ax.imshow(np.ma.masked_invalid(grid), cmap=cmap, aspect="auto", vmin=0)
    ax.set_yticks(np.arange(len(years)))
    ax.set_yticklabels([str(y) for y in years])
    ax.set_xticks([w - 1 for w in WEEK_TICKS])
    ax.set_xticklabels([f"第 {w} 週" for w in WEEK_TICKS])
    ax.grid(False)
    ax.set_xticks(np.arange(54) - 0.5, minor=True)
    ax.set_yticks(np.arange(len(years) + 1) - 0.5, minor=True)
    ax.grid(which="minor", color="white", linewidth=0.6)
    ax.tick_params(which="minor", size=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(f"腸病毒門診就診占比：{years[0]}–{years[-1]} 年逐週", loc="left")
    cbar = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.02)
    cbar.set_label("每千門診人次", fontsize=10, color=NEUTRAL["700"])
    cbar.ax.tick_params(labelsize=9)
    cbar.outline.set_visible(False)
    ax.legend(handles=[Patch(facecolor=NEUTRAL["300"],
                             label="灰色＝無資料（該年沒有這一週，或還沒到）")],
              loc="upper left", bbox_to_anchor=(0, -0.09), frameon=False,
              fontsize=9, handlelength=1.2)
    add_source(fig, "健保門診及住院就診人次統計－腸病毒", "門診，全國，依就診週別", updated)
    save(fig, "od-03-enterovirus-heatmap")


# ============== 範例 4:流行曲線(本土登革熱,每週)==============
def example_dengue_epidemic_curve(weeks, cases, updated):
    """直條代表每週病例數,X 軸用週起始日(日期物件),只標高峰"""
    print(f"[4] {OUTBREAK_YEAR} 年本土登革熱流行曲線")
    x = [epi_week_start(OUTBREAK_YEAR, w) for w in weeks]
    peak = int(np.argmax(cases))

    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.bar(x, cases, color=PRIMARY, width=5.6, align="edge")
    ax.annotate(f"高峰：第 {weeks[peak]} 週（{x[peak]:%-m/%-d} 起）\n{cases[peak]:,} 例",
                (x[peak] + timedelta(days=2.8), cases[peak]),
                xytext=(-14, 4), textcoords="offset points",
                ha="right", va="top", fontsize=9.5, color=NEUTRAL["700"],
                linespacing=1.4)
    ax.set_ylim(0, max(cases) * 1.1)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_ylabel("每週確定病例數")
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%-m月"))
    ax.set_xlim(x[0] - timedelta(days=3), x[-1] + timedelta(days=10))
    ax.set_title(f"{OUTBREAK_YEAR} 年本土登革熱每週確定病例", loc="left")
    add_source(fig, "地區年齡性別統計表－登革熱－依發病日統計（以週為單位）",
               "依發病日，不含境外移入，橫軸為週起始日", updated)
    save(fig, "od-04-dengue-epidemic-curve")


# ============== 範例 5:排名(本土登革熱,依居住縣市)==============
def example_dengue_city_ranking(by_city, updated):
    """由大到小排序;第一名用主色,其餘中性灰;第 9 名以後合併為「其他」放最後"""
    print(f"[5] {OUTBREAK_YEAR} 年本土登革熱:縣市排名")
    data = sorted(by_city.items(), key=lambda kv: (-kv[1], kv[0]))
    total = sum(n for _, n in data)
    top, rest = data[:8], data[8:]
    labels = [c for c, _ in top] + ([f"其他 {len(rest)} 縣市"] if rest else [])
    values = [n for _, n in top] + ([sum(n for _, n in rest)] if rest else [])

    fig, ax = plt.subplots(figsize=(9, 5))
    y = np.arange(len(labels))
    ax.barh(y, values, color=[PRIMARY] + [NEUTRAL["300"]] * (len(labels) - 1), height=0.7)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    for i, v in enumerate(values):
        share = f"（{v / total:.0%}）" if i == 0 else ""
        ax.text(v + max(values) * 0.012, i, f"{v:,}{share}", va="center", fontsize=10,
                color=NEUTRAL["800"] if i == 0 else NEUTRAL["700"],
                fontweight="bold" if i == 0 else "normal")
    ax.set_xlim(0, max(values) * 1.16)
    ax.tick_params(axis="x", which="both", bottom=False, labelbottom=False)
    ax.spines["bottom"].set_visible(False)
    ax.grid(False)
    ax.set_title(f"{OUTBREAK_YEAR} 年本土登革熱確定病例：{top[0][0]}占全國 {top[0][1] / total:.0%}",
                 loc="left")
    add_source(fig, "地區年齡性別統計表－登革熱－依發病日統計（以月為單位）",
               "依發病日與居住縣市，不含境外移入", updated)
    save(fig, "od-05-dengue-city-ranking")


# ============== 範例 6:人口金字塔(本土登革熱,年齡 × 性別)==============
def example_dengue_pyramid(by_age, updated):
    """左男右女;X 軸兩側皆顯示正值;年齡由下到上由幼至老"""
    print(f"[6] {OUTBREAK_YEAR} 年本土登革熱:年齡 × 性別")
    order = ["0~4", "5~9"] + [f"{a}~{a + 4}" for a in range(10, 70, 5)] + ["70+"]
    male = [by_age[a]["M"] for a in order]
    female = [by_age[a]["F"] for a in order]

    fig, ax = plt.subplots(figsize=(8.5, 6))
    y = np.arange(len(order))
    ax.barh(y, [-v for v in male], color=PRIMARY, height=0.75, edgecolor="white", linewidth=0.5)
    ax.barh(y, female, color=CATEGORICAL[1], height=0.75, edgecolor="white", linewidth=0.5)
    ax.set_yticks(y)
    ax.set_yticklabels([a.replace("~", "–") for a in order])
    ax.set_ylabel("年齡層（歲）")
    step = 1000 if max(male + female) > 1500 else 200
    lim = (max(male + female) // step + 1) * step
    ticks = list(range(-lim, lim + 1, step))
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{abs(t):,}" for t in ticks])
    ax.set_xlim(-lim, lim)
    ax.set_xlabel("確定病例數")
    ax.axvline(0, color=NEUTRAL["400"], linewidth=1)
    ax.grid(axis="y", visible=False)
    top = len(order) - 0.35
    ax.text(-lim * 0.97, top, f"男性 {sum(male):,} 例", ha="left", va="bottom",
            fontsize=10.5, color=PRIMARY_DARK, fontweight="bold")
    ax.text(lim * 0.97, top, f"女性 {sum(female):,} 例", ha="right", va="bottom",
            fontsize=10.5, color=CATEGORICAL[1], fontweight="bold")
    ax.set_ylim(-0.6, len(order) + 0.35)
    ax.set_title(f"{OUTBREAK_YEAR} 年本土登革熱確定病例的年齡與性別分布", loc="left")
    add_source(fig, "地區年齡性別統計表－登革熱－依發病日統計（以月為單位）",
               "依發病日，不含境外移入；最高一組為 70 歲以上", updated)
    save(fig, "od-06-dengue-pyramid")


# ============== 範例 7:資料完整性(境外移入登革熱,當月未結束)==============
def example_dengue_imported_incomplete(imported, updated):
    """M3:最新一個月還沒過完,用淺階直條 + 界線標註,避免被讀成「下降」

    M3 為 opt-in。這裡使用的理由來自資料本身:檔案更新於月中,
    最後一個月只涵蓋到更新日。更新日剛好是月底時就不標示。
    """
    print("[7] 境外移入登革熱每月病例(最新月份未完整)")
    months, (y, m) = [], (updated.year - 1, 1)
    while (y, m) <= (updated.year, updated.month):
        months.append(date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    cases = [imported[(d.year, d.month)] for d in months]
    month_end = (updated + timedelta(days=1)).month != updated.month
    k = 0 if month_end else 1
    m_ok, m_inc = split_incomplete(months, k)
    c_ok, c_inc = split_incomplete(cases, k)

    # 直條畫在月中,刻度對齊直條中心;24 個月逐月標會擠在一起,
    # 所以每季標一次(1、4、7、10 月),1 月下方加年份
    mid = timedelta(days=15)
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    ax.bar([d + mid for d in m_ok], c_ok, color=PRIMARY, width=22, label="每月境外移入病例")
    if k:
        ax.bar([d + mid for d in m_inc], c_inc, color=PRIMARY_LIGHT, width=22,
               label="當月尚未結束")
        mark_incomplete(ax, m_inc[0],
                        label=f"{updated.month} 月尚未結束\n（資料至 {updated:%-m/%-d}）")
    ax.set_ylim(0, max(cases) * 1.22)
    ax.set_xlim(months[0] - timedelta(days=6), months[-1] + timedelta(days=95))
    ax.set_ylabel("確定病例數")
    labelled = [d for d in months if d.month in (1, 4, 7, 10)]
    ax.set_xticks([mdates.date2num(d + mid) for d in labelled])
    ax.set_xticklabels([f"{d.month}月\n{d.year}" if d.month == 1 else f"{d.month}月"
                        for d in labelled])
    ax.set_xticks([mdates.date2num(d + mid) for d in months if d not in labelled], minor=True)
    ax.tick_params(axis="x", which="minor", length=3, color=NEUTRAL["300"])
    ax.set_title("境外移入登革熱每月確定病例", loc="left")
    ax.legend(loc="upper left", ncol=2)
    add_source(fig, "地區年齡性別統計表－登革熱－依發病日統計（以月為單位）",
               "依發病日，境外移入", updated)
    save(fig, "od-07-dengue-imported-incomplete")


def main():
    apply_style()
    os.makedirs(OUT_DIR, exist_ok=True)
    print(f"輸出目錄：{OUT_DIR}")
    try:
        ili, ili_city, up_ili = load_nhi(
            "hi-outpatient-emergency-visit-influenza-like-illness", "類流感健保就診人次")
        ev, _, up_ev = load_nhi(
            "hi-outpatient-emergency-visit-enteroviral-infection", "腸病毒健保就診人次")
        weeks, weekly, up_wk = load_dengue_weekly(OUTBREAK_YEAR)
        by_city, by_age, imported, up_mo = load_dengue_monthly(OUTBREAK_YEAR)
    except DataUnavailable as e:
        print(f"無法取得開放資料：{e}\n"
              "data.cdc.gov.tw / od.cdc.gov.tw 不接受部分境外網路的連線;"
              "請在連得到這兩個網站的網路上執行。", file=sys.stderr)
        return 2
    example_ili_year_over_year(ili, up_ili)
    example_ili_six_cities(ili_city, up_ili)
    example_enterovirus_heatmap(ev, up_ev)
    example_dengue_epidemic_curve(weeks, weekly, up_wk)
    example_dengue_city_ranking(by_city, up_mo)
    example_dengue_pyramid(by_age, up_mo)
    example_dengue_imported_incomplete(imported, up_mo)
    print("完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
