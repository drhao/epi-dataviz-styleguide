# Draft Examples ── 試行中的範例

本目錄存放 **Pilot 階段** 的範例圖。對應的規範還在試行,**不視為 reference 等級的官方範例**。

## 目前狀態

**Pilot 試行中:M3 資料完整性 modifier**([RFC 2026-12-01](../../../../docs/rfcs/2026-12-01-data-completeness.md),reference:`skill/references/M3-data-completeness.md`,`status: draft`)

Pilot 範例:

| 範例 | 內容 |
|---|---|
| `m3a-completeness-daily-incomplete.png` | 每日直條 + 移動平均,尾端未完整(淺色 + 虛線延伸 + 界線標註) |
| `m3b-completeness-missing-values.png` | 每週折線 + 移動平均,序列中間缺值 |
| `m3c-completeness-mono-alpha.png` | Pattern E 單色堆疊,未完整區段各層原色降低不透明度 |

RFC 定稿前的候選對照圖(保留作為決策紀錄):

| 範例 | 對應 RFC | 用途 |
|---|---|---|
| `m3-completeness-A-bar-fill-options.png` | [2026-12-01](../../../../docs/rfcs/2026-12-01-data-completeness.md) | 未完整區段直條樣式:淺色 / 斜紋 / 兩者並用 |
| `m3-completeness-B-ma-options.png` | 同上 | 移動平均線:截斷 / 虛線延伸 |
| `m3-completeness-C-missing-values.png` | 同上 | 缺值:DON'T vs DO |

生成腳本:`generate_m3_drafts.py`(本目錄)。候選對照圖是供定稿用的選項比較,**不是規範範例**。

過往採納紀錄:

| 範例 | 對應 RFC | 採納日期 | 移至 |
|---|---|---|---|
| `m1*-uncertainty-*.png` | [2026-06-01](../../../../docs/rfcs/2026-06-01-uncertainty.md) | 2026-06-09 | `skill/assets/examples/` 主目錄 |

## 規則(下次 Pilot 啟動時參考)

進入 Pilot 階段時:
- 對應 reference 加 frontmatter `status: draft` + `rfc: YYYY-MM-NN-name`
- 範例 PNG 命名 `<rfc-id>-<letter>-<name>.png` 或類似 modifier 編號(`m1a`、`m1b`)
- 生成腳本可暫放本目錄,但採納為 Active 後**移至** `skill/scripts/generate_examples.py` 整合進主例集
- 主目錄範例與 SKILL.md decision tree 在 **Active 後** 才更新,Pilot 期間刻意不動,避免 AI agent 把 draft 規範當成 active

完整流程見 `CONTRIBUTING.md` 的「規範新增的 RFC-lite 流程」段。
