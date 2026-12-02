# football-data.co.uk 多赛季逐场数据集

来源：<https://www.football-data.co.uk/englandm.php>（各联赛 CSV：`mmz4281/<season>/<league>.csv`）
许可与用途：football-data.co.uk 公开下载，供研究/模型标定使用；请遵守其使用条款，勿高频抓取。

## 为什么用它
本目录解决 v5.9.11 的「时变衰减 Dixon-Coles」所需**多赛季逐场历史**：
每行含 `Date / HomeTeam / AwayTeam / FTHG / FTAG / FTR`（另有 `HST/AST` 等射门数据）。
覆盖 1993-94 至今，可拼出任意多赛季逐场序列，用于带时间衰减的攻防 MLE。

## 抓取
```bash
python references/fdcuk_dataset/fetch_fdcuk.py --league E0 \
    --seasons 1819 1920 2021 2122 2223 2324 2425 --out ./E0
```
比赛：`E0`=英超 `E1`=英冠 `SP1`=西甲 `D1`=德甲 `I1`=意甲 `F1`=法甲 `N1`=荷甲 `P1`=葡超。

## 跑真实时变衰减 Dixon-Coles
```bash
python football_calc.py --fit-dc-file ./E0 --dc-half-life 180
```
输出：球队数、ρ、加权对数似然、主场优势、攻防净值 Top/Bottom。
`--dc-half-life` 为半衰期（天，默认 180≈半年）；越大越「记得久」。

## 实测（英超 7 季，2018-19 → 2024-25，2660 场）
- 收敛：loglik≈−923（稳定，无发散）；rho≈−0.015；home_adv≈0.36（≈主场多进 43%）
- 攻防净值 Top：阿森纳 / 曼城 / 利物浦 / 纽卡 / 切尔西 / 维拉 / 布伦特福德 / 伯恩茅斯
- 攻防净值 Low：沃特福德 / 谢菲联 / 南安普顿 / 哈德斯菲尔德 / 诺维奇

> ⚠️ v5.9.11 修复：旧版 `fit_dixon_coles_decayed` 用固定步长梯度上升，在上述真实数据上
> 会**发散**（loglik→−10^4）并把强队排到末位；新版改为暴露量归一化自然梯度 + 中心化 + 1D ρ 剖面。

## 局限
- football-data.co.uk **不含 xG**（仅有射门/射正）。xG 需 understat/FBref 等源，见 quick_reference。
- 赔率列（B365/PS/…）含开盘与收盘对，可用于 `--clv-file`（见 jc_market_dataset / v5.9.10）。
