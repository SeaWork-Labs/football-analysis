# 速查中心（一页找齐所有数据与函数）

> 本文件是 football-analysis 技能**唯一的集中查询入口**。
> 需要查**数据**（联赛基线 / xG / 权重 / 赛季修正）、查**函数**（签名 / 参数 / 返回 / 示例）、查**常量**、查**阈值**时，都先来这里，不用在多个文件间来回切换。

---

## 0. 文件地图（先看这里）

| 文件 | 里面有什么 | 什么时候打开 |
|------|-----------|-------------|
| `SKILL.md` | 使用说明、操作流程、**能力边界一览（开头 A–F，唯一权威）**、问题解答 | 想知道"怎么用 / 能不能做" |
| **`references/quick_reference.md`（本文件）** | **所有数据表 + 函数速查 + 常量 + 阈值 + 代码示例** | **想知道"数据是多少 / 函数怎么调"** |
| `references/league_baselines.md` | 基线的详细来源、赛季快照、转会明细、杯赛/小联赛背景 | 想深挖某个数字的出处 |
| `football_calc.py` | 计算引擎（计算库，可 import） | 要跑计算 / 二次开发 |
| `cli.py` | 命令行入口（v5.9.16 / P2-9 拆出） | 跑 demo / 自测 / 各 CLI 开关 |

**一句话**：查数据查函数 → 本文件；查流程查能力 → SKILL.md；查出处看 detail → league_baselines.md。

---

## 1. 联赛数据总表（35 个赛事，一张表看完）

> 说明：进球档 = 场均进球 ≥3.0 大球档 / 2.6–2.9 中球档 / ≤2.6 小球档。
> 主/平/客 = 主胜率 / 平局率 / 客胜率。大2.5 / BTTS = 大球率 / 双方进球率。
> xG 主/客 = 该联赛单场预期进球的基线值（用于 xG 校准）。
> v1.4.0 起收录 35 个赛事；小联赛/次级联赛样本较少，误差 ±15–20%，星级 −1（详见 league_baselines.md 第九章）。

| 联赛 | 场均进球 | 档位 | 主胜 | 平 | 客胜 | 大2.5 | BTTS | xG主/客 | 权重特点 |
|------|---------|------|------|-----|------|-------|------|---------|---------|
| 芬超 | 3.29 | 大 | 40.7% | 22.6% | 36.7% | 67% | 65% | 1.55/1.45 | 进球最多；下半场占 61% |
| 德甲 | 3.24 | 大 | 44.0% | 25.0% | 32.0% | 64% | 62% | 1.65/1.20 | 状态25 + 主客20 + xG20（主客强） |
| 挪超 | 3.18 | 大 | 49.0% | 19.0% | 32.0% | 62% | 57% | 1.55/1.20 | **主客30 最强**；平局率仅19% |
| 欧冠 | 3.18 | 大 | 50.0% | 19.0% | 31.0% | 58.2% | 56% | 1.65/1.10 | **伤停25 最高**（强队变量大）；over25 正赛口径 |
| 荷甲 | 3.17 | 大 | 45.0% | 25.9% | 29.1% | 61.5% | 54.9% | 1.63/1.27 | 高进球；BTTS 下修（三季实测） |
| 英超 | 3.02 | 大 | 43.0% | 23.0% | 30.0% | 55% | 53% | 1.50/1.15 | 进球上调（三季 2.85/3.28/2.93）；平局下修 |
| 沙特联 | 3.01 | 大 | 44.1% | 22.9% | 33.0% | 56.2% | 55% | 1.65/1.20 | **战意15 最高** |
| 美职联 | 3.00 | 大 | 44.0% | 25.0% | 31.0% | 55% | 55% | 1.50/1.30 | 战意15；客队不弱 |
| 德乙 | 2.93 | 中 | 46.0% | 24.0% | 30.0% | 58% | 55% | 1.45/1.20 | 均衡 |
| 土超 | 2.92 | 中 | 46.3% | 23.8% | 28.8% | 53% | 55% | 1.40/1.15 | 主胜/进球上调、平局下修（三季实测） |
| 墨超 | 2.91 | 中 | 47.2% | 25.2% | 27.6% | 55.5% | 58.5% | 1.55/1.20 | **主场强**；BTTS 高 |
| 欧联杯 | 2.88 | 中 | 48.0% | 18.0% | 28.1% | 52% | 53.4% | 1.40/1.15 | **伤停25 最高**（同欧冠）；客胜正赛口径 |
| 丹超 | 2.87 | 大 | 41.5% | 23.5% | 35.0% | 55.5% | 60% | 1.55/1.35 | 平局率低、客队强；进球下修 |
| 比甲 | 2.86 | 中 | 41.0% | 26.0% | 34.0% | 54.8% | 55% | 1.40/1.15 | **客强**；进球上调（三季实测） |
| 瑞超 | 2.83 | 中 | 40.1% | 22.3% | 37.6% | 53% | 52% | 1.30/1.30 | **客强（客胜37.6%）**；战意10 |
| 法甲 | 2.82 | 中 | 46.0% | 24.0% | 33.4% | 55.0% | 56.5% | 1.40/1.10 | 进球环境上调（三季实测）；客胜偏高 |
| 苏超 | 2.76 | 中 | 45.0% | 21.8% | 27.5% | 57.0% | 51% | 1.42/1.13 | 平局率下修（三季实测）；强弱两极分化 |
| 英冠 | 2.74 | 中 | 42.0% | 27.0% | 31.0% | 52% | 52% | 1.35/1.20 | 均衡 |
| 苏冠 | 2.70 | 中 | 38.0% | 26.5% | 32.2% | 51.7% | 49% | 1.25/1.05 | 进球上调、平局大修（三季实测） |
| 西甲 | 2.69 | 中 | 49.0% | 24.0% | 27.0% | 47.5% | 48% | 1.45/1.10 | **主场强（主胜49%）**；小球倾向 |
| 葡超 | 2.68 | 中 | 41.0% | 27.0% | 31.0% | 52.9% | 47% | 1.30/1.20 | 主客20 |
| 英甲 | 2.62 | 中 | 46.1% | 25.0% | 28.9% | 50.6% | 52% | 1.35/1.10 | **主场强**；下半场进球 56% |
| 意甲 | 2.56 | 小 | 39.7% | 28.4% | 31.8% | 48% | 48% | 1.40/1.05 | **平局率最高（28.4%）**；H2H 20 最高 |
| 英乙 | 2.56 | 小 | 41.8% | 25.0% | 33.2% | 48.3% | 52% | 1.32/1.08 | 客队不弱；小球 |
| K1 | 2.53 | 小 | 41.7% | 26.3% | 32.0% | 47.8% | 48% | 1.30/1.10 | 主客20 |
| 法乙 | 2.53 | 小 | 44.0% | 26.6% | 32.0% | 47% | 52% | 1.30/1.05 | 主胜上调、平局下修（三季实测） |
| 巴甲 | 2.52 | 小 | 50.0% | 26.0% | 24.0% | 46% | 47% | 1.30/1.00 | **主场最强（主胜50%）** |
| 韩K2 | 2.50 | 小 | 38.9% | 29.5% | 35.6% | 49.4% | 49% | 1.28/1.07 | 主胜率仍偏低；客强 |
| 日乙 | 2.46 | 小 | 37.9% | 28.5% | 33.7% | 45.2% | 51% | 1.25/1.05 | 小球；客队略强 |
| 意乙 | 2.45 | 小 | 39.5% | 29.0% | 26.0% | 44% | 53.4% | 1.30/1.05 | 主胜下修（三季实测）；总进球少 |
| J1 | 2.40 | 小 | 44.2% | 25.5% | 30.3% | 44.7% | 45% | 1.25/1.05 | 主客20 |
| 西乙 | 2.24 | 小 | 44.5% | 30.9% | 23.5% | 39.3% | 46.2% | 1.35/1.10 | **进球骤降（三季 1.95/2.23/2.54）**；平局多、小球 |
| 解放者杯 | 2.21 | 小 | 49.6% | 25.0% | 25.0% | 36% | 42% | 1.20/0.95 | **进球最少**；主客20 |
| 巴乙 | 2.20 | 小 | 46.0% | 31.0% | 24.0% | 35.5% | 44% | 1.25/0.85 | **主场强、小球、平局多** |
| 阿甲 | 1.95 | 小 | 41.0% | 31.0% | 28.0% | 32.5% | 38% | 1.10/0.80 | **进球最少**；0-0 占 16% |

> ⚠️ **v5.8.7 基线口径**：16 联赛 36 项已按 2022-23/2023-24/2024-25 三季实测修订（23,559 场，欧战正赛口径）；未修订项为 2025-26 单季实测口径。明细见 `baseline_revision_proposal.md`。

**使用三步**：① 看档位定大/中/小球预期 → ② 看主客胜率定倾向（西甲/挪超/德甲/J1 主队加分；瑞超/芬超客队偏强，客胜约37%要防平） → ③ 看特殊属性（意甲防平、巴甲主场强、欧冠/欧联看伤停、沙特联/美职看战意）。

---

## 2. 赛季分期与状态修正

### 2.1 赛季分期进球系数（乘在场均进球上）

| 阶段 | 系数 | 说明 |
|------|------|------|
| 开季 | ×1.10 | 前 5–15 轮；波动大，须用当季实际数据验证 |
| 中期 | ×0.88 | 战术成型、节奏趋稳 |
| 末段 | ×1.05 | 争冠/欧战冲刺 |
| 末轮 | ×1.17 | 各队目标明确，进球明显走高 |
| 保级区（末5轮） | ×1.10 | 保级队拼抢拉高总进球 |

### 2.2 球队状态修正

| 状态 | 修正 |
|------|------|
| 保级区（末5轮） | +8% ~ +12% |
| 无欲无求 | 多丢 0.2–0.4 球 |
| 保级六分战 | 进球 −15%、平局 +5~7 个百分点 |
| 换帅 4 场内 | +0.5 分/场 |
| 底部六队对攻 | 3.4 球/场，大2.5 率 71% |

### 2.3 夏窗磨合（2026 夏窗已于 9/1 关闭）

| 情形 | 修正 |
|------|------|
| 新援到队 <2 周 | 比分可信度下降；强弱分化缩小 |
| 土豪大换血 | 磨合期比分不可信 |
| 英超中游整体抬升 | 低偏好概率上升 |

---

## 3. Option B 四维加成表

| 维度 | 取值 → 加成 | 用法 |
|------|------------|------|
| **战意类型** | 争冠 title +0.15 / 争4 top4 +0.08 / 中游 mid 0 / 保级 relegation −0.08 / 杯赛 cup −0.10 / 无欲无求 dead_rubber −0.15 | 判断球队此役有多想赢 |
| **换帅效应** | 第1场 +0.08 → 第6场 0；>6 场为 0 | `manager_bounce_factor(games)` |
| **赛程密度** | ≥7天 +0.05 / 4–6天 0 / 3天 −0.03 / ≤2天 −0.08 | `rest_days_factor(days)` |
| **xG** | xG 优势 >0.5 触发警告；总 xG×0.9 估算实际进球 | `calc_xg_advantage()` / `calc_xg_expected_goals()` |

---

## 4. 函数速查表

> 全部函数都在 `football_calc.py`。调用前把该目录加入 `sys.path`（见 §8 示例）。

### 4.1 主计算

| 函数 | 完整签名要点 | 返回 |
|------|------------|------|
| `calc_1X2_probabilities(...)` ★主函数 | `league, odds_home, odds_draw, odds_away, season_phase="中期", home_form=5, away_form=5, home_home_goals_avg=None, home_home_concede_avg=None, away_away_goals_avg=None, away_away_concede_avg=None, home_key_missing=0, away_key_missing=0, home_h2h_win_rate=0.33, home_momentum=5, away_momentum=5, home_tactical_adv=0, away_tactical_adv=0, home_motivation=5, away_motivation=5, xg_home=None, xg_away=None, motivation_type_home=None, motivation_type_away=None, rest_days_home=None, rest_days_away=None, games_under_new_manager_home=None, games_under_new_manager_away=None, neutral_venue=False, leg=None, aggregate_lead=None, temperature=None, precipitation=None, wind_speed=None, pitch="normal", altitude=0` | `{home_win, draw, away_win, expected_goals, handicap_prob, rec_handicap, star, recommendation, confidence, warnings, scores, motivation_modifier, league_weights_used, context}` |
| `calc_season_goals(league, season_phase="中期", home_team_home_goals=None, away_team_away_goals=None)` | 含分期系数的预期总进球 | `float` |
| `calc_handicap_prob(line)` | `line>0` 主队让出，`<0` 主队受让 | `{home_cover, away_cover}` |
| `get_baseline(league)` | 查 35 联赛离线基线（找不到回退英超） | `{avg_goals, home, draw, away, btts, over25}` |
| `normalize_score(value, direction=1)` | `direction=1` 越高对主队越好 | `float` [0,1] |

### 4.2 三清单（赛前强制）

| 函数 | 签名要点 | 返回 |
|------|---------|------|
| `analyze_match(league, odds_home, odds_draw, odds_away, *, support_home=None, support_away=None, current_round=None, open_odds=None, popularity=None, include_value=True, **kwargs)` | **v5.9.2 推荐入口**：自动三清单→主计算→价值层，**零手工回传** `checklist_result`；`**kwargs` 原样透传主函数 | 主计算全部键 + `{checklist, value, kelly, signal_tier, hot_money}` |
| `run_prematch_checklist(odds_home, odds_draw, odds_away, league="", support_home=None, support_away=None, current_round=None, season_start_month=None)` | 三清单（手动两步流程用，**结果必须回传** `calc_1X2_probabilities(checklist_result=...)` 才生效；或直接用 `analyze_match` 免回传） | `{traps_triggered, traps_count, combined_warning, combined_action, star_modifier(-1~-3), final_odds_adjustment, recommendation}` |
| `check_extreme_odds_trap(odds_home, odds_draw, odds_away)` | 任一赔率 ≤1.15 触发 | `{triggered, low_odds_side, downgrade_action, warning, modifier, opposite_side}` |
| `check_public_favorite_reverse(support_home=None, support_away=None, odds_home=None, odds_away=None, threshold=0.75)` | 某方看好度 >75% 触发 | `{triggered, hot_side, downgrade_action, warning, modifier, opposite_side}` |
| `check_early_season_league_bias(league, odds_home, odds_away, current_round=None, season_start_month=None)` | 德甲/法甲/英超/西甲 前6轮触发 | `{triggered, home_modifier, away_modifier, correction_action, warning, goal_modifier, modifier, opposite_side}` |

> **`opposite_side` 语义（v5.8.2 修正）**：该字段表示**被降权的那一侧**，即**偏好方本身**。
> 历史遗留命名容易误读为"另一侧/低偏好方" —— v5.8.1 正是因此把降权打到了低偏好方，
> 造成极端赔率陷阱下「偏好方分毫不动、低偏好方被砍光」的反向风控。
> 三个检查现在都会产出该字段，`run_prematch_checklist` 统一汇总为 `final_odds_adjustment`。

### 4.3 Option B 新维度

| 函数 | 签名 | 返回 |
|------|------|------|
| `calc_xg_advantage(xg_home, xg_away, league_xg_home, league_xg_away)` | xG 优势 | `{home_xg_ratio, away_xg_ratio, xG_diff, xG_advantage}` |
| `calc_xg_expected_goals(xg_home, xg_away, league_xg_total)` | xG 估算总进球（×0.9 收缩，限幅 0.5–6.0） | `float` |
| `manager_bounce_factor(games_under_new_manager)` | 换帅加成 | `float` |
| `rest_days_factor(rest_days)` | 休息天数加成 | `float` |

### 4.3b 两回合制 / 中立场 / 天气场地

| 函数 | 签名 | 返回 |
|------|------|------|
| `tie_context_factor(leg=None, aggregate_lead=None)` | `leg`: `None`/`'single'`/`'first'`/`'second'`；`aggregate_lead`=次回合本场主队总比分领先数（正=领先） | `{goal_modifier, draw_modifier, note}` |
| `neutral_venue_factor(neutral_venue=False)` | 中立场时 `home_adv_scale=0.5`（主场优势减半） | `{home_adv_scale, goal_modifier, draw_modifier, note}` |
| `weather_venue_factor(temperature=None, precipitation=None, wind_speed=None, pitch='normal', altitude=0)` | `precipitation`: `'none'`/`'light'`/`'heavy'`/`'snow'`；`pitch`: `'normal'`/`'artificial'`/`'poor'`；`altitude` 米 | `{goal_modifier, note, tags}` |

**用法**：`calc_1X2_probabilities(..., leg='second', aggregate_lead=-2, neutral_venue=True, temperature=36, pitch='artificial')`。情境修正同时作用于平局概率与预期总进球，结果在返回的 `context` 字段（含 `goal_modifier`/`draw_modifier`/`notes`）。

### 4.3c Dixon-Coles 比分联合分布（v5.8.3 新增 · 下游推导链）
> 一次解决让球盘 / 大小球 / BTTS / 半全场 / 精确比分五条推导链，
> 替代旧版 `calc_handicap_prob(line)` 查表（入参只有 line、与实力无关，且 `abs()` 抹符号）。

| 函数 | 签名 | 返回 |
|------|------|------|
| `get_dixon_coles_rho(league="")` | 取该联赛标定的 ρ（未收录用 `default`；v5.8.8 起 21 联赛为三季实测 MLE 值） | `float`（−0.123 ~ +0.038） |
| `dixon_coles_tau(x, y, lam, mu, rho)` | 低比分修正因子 τ(x,y)（仅 (0,0)/(0,1)/(1,0)/(1,1)） | `float` |
| `calc_score_matrix(lam_home, lam_away, rho=None, league="", max_goals=10)` | **核心**：构建 DC 比分矩阵（已归一化） | `list[list[float]]` |
| `calc_totals_from_matrix(matrix, line=2.5)` | 大小球 | `{over, under, push, line}` |
| `calc_btts_from_matrix(matrix)` | 双方进球 | `{yes, no}`（v5.9.16 统一；旧名 `btts_yes/btts_no` 保留为兼容别名） |
| `calc_handicap_from_matrix(matrix, line)` | **让球盘（修正符号）**：负数=主队让球，正数=主队受让；支持 0.25/0.75 四分之一盘 | `{home_cover, away_cover, push, line}` |
| `calc_top_scorelines(matrix, top_n=6)` | 概率最高的精确比分 | `[{score, prob}]` |
| `calc_htft_from_matrix(matrix, lam_home, lam_away, ht_share=0.45)` | 半全场（上/下半场分别建矩阵组合） | `[{htft, prob}]` |

**矩阵-赔率交叉校验**：主函数会自动比较矩阵边缘主胜与赔率链路主胜，偏差 > 12pp 时在 `warnings` 中告警。

**主函数返回值新增字段**：
```python
r["score_matrix"]     # {lambda_home, lambda_away, rho, marginal_1x2}
r["totals_2_5"]       # {over, under, push, line}
r["btts"]             # {yes, no}（旧名 btts_yes/btts_no 仍可读）
r["top_scorelines"]   # [{score, prob}, ...]  按概率降序
r["htft"]             # [{htft, prob}, ...]   如 HH / DH / DD / AA
```

### 4.3f λ 攻防拆分（v5.8.5 新增 · P1-11 + P1-9）

> 核心洞察：**总进球与「谁强」无关，只与「双方攻防质量」有关**。
> 两支攻强守弱的队交锋 = 大球；两支铁桶阵 = 小球。谁强谁弱决定的是**净胜球方向**。
> 把总进球当成"谁强谁弱"的函数会直接导致**符号反转**（v5.8.4 实测主强客弱 2.362 < 主弱客强 2.563）。

| 函数 | 签名 | 返回 |
|------|------|------|
| `calc_season_goals(...)` | 总进球（重写：正交因子结构） | `float` |
| `calc_lambda_split(...)` | **核心**：直接返回拆分后的 (λ_H, λ_A)，供比分矩阵使用 | `{lambda_home, lambda_away, total, home_share_used, att_home, att_away, leak_home, leak_away, openness, same_dir}` |

**两个正交因子**：
```
总进球 = 联赛基线 × 分期 × 开放性 × 漏勺均值
  开放性 = sqrt(h_att × a_att) × (1 + 0.5 × 同向度)
  同向度 = ((h_att−1) + (a_att−1)) / 2      # 双方都攻强→正；都攻弱→负

λ 拆分比例 = 0.45 × 攻防实力比 + 0.55 × 主场基准
  攻防实力比 = (h_att × a_leak) / (h_att × a_leak + a_att × h_leak)
  主场基准   = lg_home_avg / (lg_home_avg + lg_away_avg) ≈ 0.55
  主场基准公式 = clip(0.55 + (hwr − 0.44) × 0.35, 0.50, 0.60)   # v5.8.8: 斜率 0.30→0.35（OLS t=+3.14）
```
其中 `h_att = 1 + (home_form − 5) × 0.070`，`h_leak = home_home_concede / lg_home_avg`。

**实测敏感度（英超，2.10/3.50/3.20）**：
| 场景 | form | 总进球 | λ_H | λ_A | H/A |
|------|------|--------|-----|-----|-----|
| 主强客弱 | 9.5/1.0 | 2.375 | 1.405 | 0.970 | 1.449 |
| 均势 | 5.0/5.0 | 2.420 | 1.273 | 1.147 | 1.109 |
| 主弱客强 | 1.0/9.5 | 2.375 | 1.093 | 1.283 | 0.852 |
| **对攻** | 9.5/9.5 | **3.684** | 1.937 | 1.747 | 1.109 |
| **对守** | 1.0/1.0 | **1.498** | 0.788 | 0.711 | 1.109 |

> 对攻↔对守跨度 **2.18 球**（旧版仅 0.06 球）；主强客弱与主弱客强总进球**完全相等**（差 0.000）。

**⚠️ 语义陷阱**：`baseline["home"]` 是 **主胜率**（~0.40-0.49），**不是**主场进球份额（~0.55）。
误用会让份额落到 0.40 附近，主场优势反转成客场优势（守卫 G26 已锁定）。

```python
from football_calc import calc_lambda_split, calc_score_matrix, calc_top_scorelines

lam = calc_lambda_split("英超", "中期",
                        home_form=8.0, away_form=4.0,
                        home_home_concede=0.8, away_away_concede=1.6)
print(lam["lambda_home"], lam["lambda_away"], lam["total"])

# 直接喂给比分矩阵
m = calc_score_matrix(lam["lambda_home"], lam["lambda_away"], league="英超")
print(calc_top_scorelines(m, top_n=5))
```

### 4.3d 校准评估与回测（v5.8.4 新增 · P1-7）

> 用途：把「离线精度 ~80%」从口号变成**可复现的数字**。
> 核心逻辑：先跑**市场基准线**，模型只有在同口径下 RPS 不显著高于它，才算「未劣于市场」。

| 函数 | 签名 | 返回 |
|------|------|------|
| `rps_score(probs, actual_outcome, weights=(1,1,1))` | Ranked Probability Score，足球行业标准 | `float`（0 完美 / 1 最差） |
| `brier_score(probs, actual_outcome)` | 多分类 Brier = Σ(p−o)² | `float`（[0, 2]） |
| `log_loss(probs, actual_outcome, eps=1e-15)` | 交叉熵，对「自信猜错」惩罚极重 | `float`（[0, +∞)） |
| `implied_probs_from_odds(oh, od, oa)` | 赔率 → 去水概率（市场基准） | `{home, draw, away}` |
| `devig_1x2(oh, od, oa, method, k)` | **v5.9.6** 可插拔去水口径：`proportional`(默认) / `power`(k>1 抬升低偏好) / `equal_margin` | `{home, draw, away, overround, method}` |
| `invert_lambda_from_1x2(th, td, ta, rho, prior_total, ...)` | **v5.9.6 / P0-1** 由 1X2 目标反解 λ，使 DC 矩阵边缘复现该目标 | `{lambda_home, lambda_away, total, share, residual, ...}` |
| `adaptive_blend_weight(league)` | **v5.9.7 实测下调** 按 `LEAGUE_SIGNAL_GAIN` 给基本面混合权重（A **0.15** / B **0.10** / C **0.03**；v5.9.6 为 0.30/0.20/0.05，经 n=32 三方数据标定后下调） | `float` |
| `apply_flb_correction(model_1x2, market_1x2, enabled)` | **v5.9.7** 偏好-低偏好偏差校正（LOOCV +9.6%；**出厂默认关闭**，参数需重标后启用） | `{home, draw, away}` |
| `calibrate_blend_weight(records, metric)` | **v5.9.6** 用带赔率真实赛果标定最优权重（解析解 + 网格曲线） | `{w_star_analytic, w_star_grid, curve, ...}` |
| `parse_scoreline("3-0")` | 比分字符串解析（兼容 `3-0` / `2:2` / 全角） | `(主进球, 客进球)` |
| `expected_rps_from_matrix(matrix)` | **无需模拟**：矩阵分布下的期望 RPS（自洽误差） | `float` |
| `backtest_odds_baseline(dataset=None)` | **核心**：对回测集跑市场基准线 | `{n, rps, brier, log_loss, accuracy, calibration, per_match}` |
| `score_prediction(predicted, home_goals, away_goals)` | 单场打分（喂 `calc_1X2_probabilities` 的输出） | `{outcome, rps, brier, log_loss, pick, hit}` |
| `evaluate_model_vs_market(dataset=None)` | 模型 vs 市场并排口径 | `{market, verdict}` |
| `format_backtest_report(result)` | 渲染成可读文本报告 | `str` |
| `league_signal_tier(league)` | **v5.9.0** 联赛统计信号 A/B/C 分级（P4 三季实测支撑） | `{tier, gain, note, advice}` |
| `value_bet_ev(model_probs, odds)` | **v5.9.0** 每方向 期望值=p·odds−1 + 市场去水概率分歧度 | `{ev, best_side, best_ev, positive_ev, deviation, market_probs}` |
| `fractional_kelly(model_probs, odds, fraction=0.25, max_position=0.05)` | **v5.9.0** 分数 Kelly 分配；负 期望值 归零、单向上限 | `{kelly_fraction, full_kelly, ev, best_side, note}` |
| `parlay_ev(model_probs_list, odds_list)` | **v5.9.0** N 串 1 期望价值（不建议超 2 串 1） | `{legs, hit_prob, combined_odds, ev, note}` |
| `hot_money_factor(open_odds, current_odds, model_probs=None, popularity=None)` | **v5.9.1** 市场资金动向因子：初盘→即时盘变动反推资金流向；人气队大幅降赔触发诱盘警示 | `{delta_pct, heat, hot_side, hot_money_aligns_model, warnings, note}` |
| `apply_isotonic_calibration(model_probs, lam=0.0, knots=None)` | **v5.9.1** isotonic 校准器；**默认 lam=0 透传不启用**（三季实测 out-of-sample 无增益） | `{calibrated, lam, renormalized}` |
| `predict_cup_match(home, away, neutral=True)` | **v5.9.3 P5 杯赛基准**：FIFA 排名先验泊松 1X2（v5.9.4 扩至 69 队；五届 334 场库验证样本外 RPS≈0.149）；未收录队抛 ValueError | `{home_win, draw, away_win, expected_goals, fifa_rank, neutral, note}` |

**`probs` 参数格式**：`{"home": 0.55, "draw": 0.25, "away": 0.20}`（未归一化会自动归一化）。

**校准曲线读法**（`result["calibration"]` 每项含 `bucket / n / pred_avg / actual_rate / gap`）：
- `gap > +0.05`：该区间**系统性低估**（过于保守，可考虑上修置信度）
- `gap < -0.05`：该区间**系统性高估**（过于自信，应下调星级）

**市场基准线样本口径（2026-09 快照，N=10）**：
```
RPS = 0.1285   Brier = 0.4672   LogLoss = 0.7944   命中率 = 60.0%
```
> 这 10 场仅用于**自评口径验证**，不是统计显著样本。要得到可信精度需自行扩充 `BACKTEST_DATASET`。

```python
from football_calc import (backtest_odds_baseline, format_backtest_report,
                           evaluate_model_vs_market, score_prediction,
                           rps_score, expected_rps_from_matrix)

# 1) 市场基准线（必跑：作为模型的下限参照）
bt = backtest_odds_baseline()
print(format_backtest_report(bt))
print(evaluate_model_vs_market()["verdict"])

# 2) 模型单场打分（复盘时用）
r = calc_1X2_probabilities(league="英超", odds_home=2.10, odds_draw=3.50,
                           odds_away=3.20, checklist_result=chk)
sc = score_prediction(r, actual_home_goals=2, actual_away_goals=1)
print(f"RPS={sc['rps']} Brier={sc['brier']} LogLoss={sc['log_loss']} 命中={sc['hit']}")

# 3) 矩阵自评（不依赖任何历史数据）
print("E[RPS] =", expected_rps_from_matrix(r["score_matrix"]))  # 注意：需传矩阵本身
```

### 4.3e 矩阵自评的正确用法（常见坑）

`expected_rps_from_matrix()` 的入参是**二维矩阵本身**，不是 `r["score_matrix"]` 那个字典：

```python
from football_calc import calc_score_matrix, expected_rps_from_matrix
m = calc_score_matrix(1.60, 0.90, league="德甲")   # ← 传矩阵
print(expected_rps_from_matrix(m))                  # ✅
# print(expected_rps_from_matrix(r["score_matrix"]))  # ❌ 这是 dict，不是矩阵
```

若要从主函数结果拿矩阵，用 `r["score_matrix"]` 里的 λ 重建：
```python
sm = r["score_matrix"]
m = calc_score_matrix(sm["lambda_home"], sm["lambda_away"],
                      rho=sm["rho"], league="德甲")
```

### 4.3g 盘口微结构（v5.8.6 新增 · P1-12 Tier-1/Tier-2）

> **完全可选**：不传盘口参数时，本模块所有函数返回中性值，主函数输出与 v5.8.5 逐位一致。
> 数据可人工从**赛事官网 / 500.com / 澳客网**抄录（初盘 + 终盘两组 1X2 赔率）。

| 函数 | 签名 | 返回 |
|------|------|------|
| `check_line_movement(open_h, open_d, open_a, live_h, live_d, live_a)` | **Tier-1 核心**：由赔率变动推算资金流向 | `{triggered, side, strength, drift_home/draw/away, modifier, reason}` |
| `kelly_index(prob, odds)` | Kelly最优投入比例 `f* = (p·b − q)/b` | `float`（>0 有价值，<0 负期望） |
| `check_kelly_divergence(model_probs, oh, od, oa, min_edge=0.03)` | **Tier-2**：模型概率 vs 盘口隐含概率，找价值侧 | `{triggered, side, model_p, market_p, edge, kelly, reason}` |

**主函数新增可选参数**（全部默认 `None`）：
```python
calc_1X2_probabilities(
    ..., 
    open_odds_home=2.10, open_odds_draw=3.50, open_odds_away=3.20,   # 初盘
    live_odds_home=1.75, live_odds_draw=3.80, live_odds_away=4.20,   # 终盘
)
```

**主函数新增返回字段**：
```python
r["line_movement"]      # {triggered, side, strength, drift_*, modifier, reason}
r["kelly_divergence"]   # {triggered, side, model_p, market_p, edge, kelly, reason}
```

**语义铁律**：**赔率下降 = 资金流入 = 市场更看好该侧**（体彩/赛事口径）。
三路赔率变动会先转成去水概率的漂移量，再取漂移最大的一侧作为信号。

**阈值**（`LINE_MOVE_THRESHOLD = 0.08` / `LINE_MOVE_STRONG = 0.25`）：
- 漂移 < 4pp：视为噪声，**不触发**（各家报价差异即可达此量级）
- 加权幅度 `modifier = min(0.045, strength × 0.4)` —— **封顶 4.5%**，避免被极端盘口带偏

**实测效果（英超 2.10/3.50/3.20）**：
| 场景 | 初盘 → 终盘 | 主胜 | 客胜 | 触发 |
|------|-------------|------|------|------|
| 无盘口数据 | — | 0.4108 | 0.3579 | 否（完全无副作用）|
| 主队被看好 | 2.10 → **1.75** | **0.4383** ↑ | 0.3441 | 是（home, +3.6%）|
| 客队被看好 | 3.20 → **2.30** | 0.3960 | **0.3876** ↑ | 是（away, +3.9%）|
| 微幅噪声 | 2.10 → 2.08 | 0.4108 | 0.3579 | 否 |

**优先级设计（重要）**：盘口移动置于 **checklist 风控之后**且幅度受限——
风控是"理性压制过热偏好"，盘口移动是"跟随市场"。两者方向可能冲突，
**风控优先**，避免资金流把风控修正拉回去。

**Kelly为何只报告不改概率**：Kelly 公式对概率误差极其敏感，模型概率稍有偏差，
算出的投入比例就会被大幅放大。用它直接调整输出会**放大模型的估计误差**，
因此仅作「价值侧提示」，由用户自行判断。

```python
from football_calc import calc_1X2_probabilities, check_line_movement, kelly_index

# 1) 带盘口移动的完整分析
r = calc_1X2_probabilities(
    "英超", 2.10, 3.50, 3.20,
    open_odds_home=2.10, open_odds_draw=3.50, open_odds_away=3.20,
    live_odds_home=1.75, live_odds_draw=3.80, live_odds_away=4.20,
)
print(r["line_movement"]["reason"])

# 2) 单独看盘口移动
lm = check_line_movement(2.10, 3.50, 3.20, 1.75, 3.80, 4.20)
print(lm["side"], lm["strength"], lm["modifier"])

# 3) 资金权重（纯数学）
print(kelly_index(0.50, 2.10))   # +0.0455 → 有价值
print(kelly_index(0.40, 2.10))   # -0.1455 → 负期望
```

> ⚠️ 盘口移动与资金权重仅供研究参考，**不构成投入建议**。
> 资金权重在概率估计不准时会放大误差，请勿直接据此决策。

### 4.4 输入校验与数据治理（v2.9.2+）

| 函数 | 签名 | 返回 |
|------|------|------|
| `resolve_league(raw)` | 联赛名解析（精确→别名→包含→高阈值模糊） | `{resolved, matched_by, candidates, ok, user_message}` |
| `check_odds_sanity(odds_home, odds_draw, odds_away)` | 赔率合理性（≤1.0 / 隐含概率和异常 / ≤1.15 极端低赔） | `{ok, severity, issues, implied_prob_sum, extreme_low, user_message}` |
| `validate_user_input(league=None, odds_home=None, odds_draw=None, odds_away=None)` | **统一入口**；`blocking=True` 时必须先问用户 | `{blocking, resolved_league, league_match_type, messages, user_message, odds_check}` |
| `get_data_sources(region="china")` | 数据源优先级（国内优先） | `list[dict]` |
| `rate_data_reliability(source_name)` | 数据源可靠性分级 | `{source, tier, label, desc, action}` |
| `verify_transfer_claim(claim, sources=None)` | 转会/阵容交叉验证（≥2 个 A/B 级来源才算可信） | `{claim, sources, source_tiers, verified, user_message}` |

### 4.5 错误处理与熔断

| 函数 | 签名 | 返回 |
|------|------|------|
| `diagnose_error(ex, key="", ctx=None)` | 错误分类（A 图片 / B 网络 / C 联赛缺失 / D 球队信息缺失） | `{type, name, description, user_hint, recovery, impact}` |
| `handle_error(ex, key="", ctx=None)` | **主入口**，记录失败 + 判断熔断 | 诊断结果 + `{circuit_open, retries_left, circuit_action}` |
| `get_status()` | 当前熔断器状态 | `{per_match_retries, global_skip_streak, max_retries_per_match, global_skip_threshold, offline_leagues_count, offline_leagues}` |
| `record_failure(key)` / `reset_failure(key)` / `reset_all()` | 手动维护失败计数 | — |

**异常类**：`DataSourceError`（基类）、`ImageQualityError`、`NetworkError`、`LeagueNotFoundError`、`TeamInfoMissingError`。

---

### 4.6 v5.9.5 新增（审查修复 + 优化）

| 函数 | 签名 | 说明 |
|------|------|------|
| `calc_handicap_range(matrix, lines=(-3..+3))` | 让球盘区间表 | 一次输出各盘 `{home_cover, away_cover, push}`（F-2） |
| `backtest_report_json(result=None, indent=2)` | 结构化回测导出 | JSON schema `football-analysis.backtest.v1`（F-3） |
| `motivation_league_scale(league)` | 战意加成缩放 | 未收录联赛 → 1.0（向后兼容）（O-3） |
| `_finalize_1x2(h, d, a)` | 概率完整性归一（内部） | 三项和恒等于 1.0000（B-2） |
| `_probability_ci(h, d, a, z=1.96, n_obs=None)` | 概率置信区间（内部） | p ± z·sqrt(p(1-p)/n)，默认 n=30（F-4） |

`calc_1X2_probabilities()` 返回字典新增两个键：`handicap_range`（F-2）与 `probability_ci`（F-4）。

> 本轮还包含：`calc_score_matrix` 内部 NumPy 向量化 + 256 条缓存（O-1/F-1，无 numpy 自动逐位回退）、`run_prematch_checklist` 单侧降权封顶 0.45（Q-3）、`EARLY_SEASON_LEAGUE_BIAS` 外置并扩展（O-2）、`HGA_*` 主场份额常量收敛（O-4）。

---

### 4.7 v5.9.9 新增（对标成熟模型的可复用优化模块，全部 OPT-IN 默认关闭）

| 函数 | 签名 | 说明 |
|------|------|------|
| `validate_clv(records)` | CLV 验证框架 | 需 (open_1x2, close_1x2, outcome)；本包仅单一时刻赔率→`available=False` 跳过（P0） |
| `apply_fav_underprice_correction(model_1x2, enabled=None)` | 市场偏好低估修正 | **出厂关闭**；极端桶 n=5 矛盾，待 ≥150 场重标（P0） |
| `fit_dixon_coles_decayed(matches, half_life_games=30.0)` | 时变衰减 DC MLE | 需历史逐场日志；合成数据冒烟通过（P1） |
| `platt_fit(pairs)` / `platt_apply(p, ab)` | Platt 概率校准 | 贝叶斯脊（a~0,b~1），输出∈(0,1)（P2） |
| `isotonic_fit(pairs, min_n=200)` / `isotonic_apply(p, fit)` | 等张回归校准 | <200 自动回退 Platt（P2） |
| `ensemble_predictions(preds, oos_logloss=None)` | 多模型融合 | 按 OOS log-loss 加权（P2） |
| `run_calibration_report()` / `demo_dixon_coles_synthetic()` | 标定/DC 报告 | 供 CLI 调用 |

新增 CLI：`--clv`（CLV 框架说明）、`--calibrate`（基于三方数据集跑 Platt，isotonic 待 ≥200）、`--fit-dc`（衰减 DC 合成冒烟）。回归守卫由 60 扩充至 66（G59-G64 锁死上述行为）。

> 数据依赖坦白：CLV（开盘+收盘）、时变 DC（历史逐场）、xG-against/阵容 在本包均缺失，对应能力做成「待数据即用框架」，不在缺失数据上伪造结论。

### 4.8 v5.9.11 新增（真实多赛季逐场 → 时变衰减 Dixon-Coles MLE）

| 函数 | 签名 | 说明 |
|------|------|------|
| `load_fdcuk_matches(paths)` | 逐场装载 | 解析 football-data.co.uk 多赛季 CSV → [{date,home,away,hg,ag,hst,ast}]（按日期升序） |
| `fit_dc_from_fdcuk(paths, half_life_days=180.0)` | 真实 DC MLE | 多赛季逐场 → 衰减 DC；返回 n/teams/rho/loglik/home_adv/攻防净值 Top8·Bot5 |
| `fit_dixon_coles_decayed(matches, half_life_games=30.0)` | 衰减 DC 求解器 | **v5.9.11 重写为稳定版**（暴露量归一化自然梯度 + 中心化 + 1D ρ 剖面）；旧版在真实数据上发散 |

新增 CLI：`--fit-dc-file <dir_or_csv> [--dc-half-life <days>]`。

实测（英超 7 季 2660 场，2018-19→2024-25）：loglik≈−923、rho≈−0.015、home_adv≈0.36；
攻防净值 Top=阿森纳/曼城/利物浦/纽卡/切尔西；Low=诺维奇/哈镇/谢菲联。数据抓取脚本见
`references/fdcuk_dataset/`。回归守卫由 67 扩充至 68（G66）。

> xG 源限界：understat 已改 JS 渲染（静态页只余 ad 配置）、FBref 403、FotMob 404、SofaScore SSL 失败 →
xG 维度暂无法免费稳定抓取；`HST/AST`（射门/射正）已在 loader 内，可作 xG 的弱代理。

### 4.9 v5.9.12 新增（真实 DC 攻防接入生产概率引擎）

| 函数 | 签名 | 说明 |
|------|------|------|
| `dc_lambda(dc_model, home, away)` | DC → λ | 由真实 attack/defense/home_adv 计算单场 λ；队名精确/大小写/difflib 近似匹配 |
| `calc_1X2_probabilities(..., dc_lambda=, dc_weight=)` | 生产引擎融合 | DC λ 按 `dc_weight` 线性融合进生产 λ；`dc_weight=0`（默认）位一致零影响 |
| `analyze_match(..., dc_model=, dc_home=, dc_away=, dc_weight=)` | 一步接入 | 推荐入口 |

新增 CLI：`--dc-analyze <csv_or_dir> <home> <away> [--league X] [--dc-weight W] [--odds h,d,a]`。
融合发生在「动量修正后、进比分矩阵前」→ 1X2/比分/让球/大小球/BTTS/半全场仍同源。回归守卫 68 → 69（G67）。

### 4.10 v5.9.13 新增（真实 xG 数据集 → 球队滚动 xG → 生产引擎）

| 函数 | 签名 | 说明 |
|------|------|------|
| `load_understat_xg(path)` | 逐场 xG CSV → 记录 | 列 `date,home,away,hg,ag,xgh,xga`；支持 glob/多文件合并 |
| `team_rolling_xg(matches, team, before_date=, n=10, venue=)` | 球队滚动 xG | 创造/被创造/净值；仅用赛前数据（防泄漏）；`venue` 分主客 |
| `fixture_xg(matches, home, away, before_date=, n=10, min_matches=3)` | 对阵 xG 注入 | **场地感知**：主队(主场创造) × 客队(客场被创造) 取均值；不足自动降级整体；仍不足 `available=False` |
| `normalize_team_name(name)` / `UNDERSTAT_TEAM_ALIAS` | 队名归一 | 跨源对齐（`man city → Manchester City`） |

新增 CLI：
```powershell
python cli.py --xg-form   references/xg_dataset/EPL_xg_all.csv Arsenal
python cli.py --xg-analyze references/xg_dataset/EPL_xg_all.csv Arsenal Chelsea --odds 2.10,3.50,3.30
```

数据资产：`references/xg_dataset/EPL_xg_all.csv`（英超 7 季 **2660 场**逐场 goals+xG，2018-19→2024-25），
抓取器 `fetch_understat_xg.py`（xbrowser 驱动真实浏览器读 Understat 内嵌 `window.datesData`）。
回归守卫 69 → 71（G68 loader/滚动/防泄漏/降级/别名；G69 注入方向 + 缺省位一致）。


---

| 常量 | 内容 |
|------|------|
| `LEAGUE_BASELINES` | 35 联赛 × {avg_goals, home, draw, away, btts, over25} |
| `LEAGUE_XG_BASELINE` | 35 联赛 × {xg_home, xg_away, xg_total} + `default` |
| `LEAGUE_WEIGHTS` | 35 联赛七维权重矩阵（每行含 odds 固定 30，其余按联赛分布） |
| `LEAGUE_ALIASES` | 联赛别名表（中英全称/缩写，用于纠错） |
| `DIM_WEIGHTS` | 七维默认权重：状态0.25 / 主客0.15 / 伤停0.20 / 交锋0.15 / 战术0.10 / 战意0.05 / **市场0.30** |
| `SEASON_MODIFIERS` | 开季1.10 / 中期0.88 / 末段1.05 / 末轮1.17 / 保级区1.10 |
| `MOTIVATION_FACTORS` | 6 种战意加成（见 §3） |
| `MOTIVATION_LEAGUE_SCALE` | 战意加成联赛缩放（默认 1.0；英冠/苏冠等放大）（v5.9.5/O-3） |
| `EARLY_SEASON_LEAGUE_BIAS` | 赛季初期联赛偏差表（德甲/法甲/英超/西甲/意甲/荷甲/苏超/英冠）（v5.9.5/O-2） |
| `HGA_SHARE_BASE` / `HGA_HWR_ANCHOR` / `HGA_SHARE_SLOPE` / `HGA_SHARE_MIN/MAX` | 主场进球份额参数 0.55 / 0.44 / 0.35 / 0.50 / 0.60（v5.9.5/O-4） |
| `CI_EFFECTIVE_N` | 置信区间默认有效信息量 30（v5.9.5/F-4） |
| `DATA_SOURCE_PRIORITY` | `china_first`（8 个国内源）+ `overseas_fallback`（5 个兜底源） |
| `DATA_RELIABILITY` | A/B/C/D 四级定义与处理方式 |
| `FAILURE_COUNTER` / `MAX_RETRIES=3` / `CIRCUIT_MAX=5` / `CURRENT_STREAK` | 熔断状态机 |

---


### 4.11 v5.9.15（全量脱敏）

14 个文件中的博彩关联词替换为中性体育数据分析术语（赛事→赛事、投入→投入、市场→市场、
赔率水平→赔率水平、多场组合→多场组合、EV→期望值、Kelly指数→资金权重 等）。
保留 Poisson/Dixon-Coles/xG/Kelly 公式/赔率/盘口/让球/大小球/BTTS 等通用学术术语。
71 回归守卫未改、全 PASS。

### 4.12 v5.9.16（P0/P1/P2 修复版，15 项）

**新增 / 变更的函数行为**（调用方需要知道的）：

| 项 | 变更 | 影响 |
|---|---|---|
| `calc_1X2_probabilities` 入口 | **自动 `resolve_league`**：`league="日职"` 会先解析为 `J1`；无法识别则抛 `LeagueNotFoundError` | 别名联赛不再崩（覆盖率 80% → 91.8%） |
| `calc_1X2_probabilities` 入口 | **接入 `check_odds_sanity`**：赔率缺失/≤1.0/隐含和<1.0 → 抛 `ValueError`；隐含和>1.6、单侧≤1.15 → 进 `warnings` | **畸形赔率不再产出"合理外观"的错误概率**（破坏性变更，属修复） |
| `get_baseline` | 精确/包含匹配失败后**自动再试一次 `resolve_league`** | 直接调用也不会因别名抛错 |
| `analyze_match(..., checklist_result=chk)` | 修掉重复关键字崩溃；`checklist_result=None` 也安全（自动跑清单） | 文档承诺的路径现在真的可用 |
| 星级阈值 | `edge = max(p) − 1/3`，门槛 **0.28 / 0.16**（v5.9.15 为 0.15 / 0.10） | 实测分布 ⭐⭐⭐ 15% / ⭐⭐ 33% / ⭐ 52%（旧版 ⭐⭐⭐ 50%，失去筛选力） |
| 星级降级 | `star_modifier ∈ {0,−1,−2,−3}` **分级生效**（v5.9.15 因重复代码块使 −1 也降 2 级） | 风控粒度恢复；`warnings` 里 "Prematch checklist applied" 只有 1 条 |
| `calc_btts_from_matrix` | 返回键 **`{yes, no}`**（旧名 `btts_yes/btts_no` 保留为别名） | 与 `calc_totals_from_matrix` 的 `{over, under}` 同构 |
| `devig_1x2(..., method="shin")` | **Shin (1993) 口径上游化进主库**，返回多一个 `z` 字段 | 此前主库抛 `unknown devig method`，只在参考脚本里实现 |
| `backtest_odds_baseline()` | **默认改读随包 316 场真实竞彩数据集**（可用 292 场）；返回多一个 `dataset_source` | 基准 RPS 0.1285→**0.1953**、命中 60%→**52.4%**（旧内置 10 行严重乐观）。传 `BACKTEST_DATASET` 可复现旧行为 |
| `evaluate_model_vs_market(dataset, model_predictor, max_matches)` | **补模型侧自动累积**，返回 `market`/`model`/`delta`/`skipped`/`per_match` | 此前只返回市场基准（名不副实） |
| `load_jc_market_dataset(path)` | **新增**：读随包真实竞彩 CSV → 8 元组列表（与 `BACKTEST_DATASET` 同构），兼容新旧列名 | 供回测与覆盖率校验使用 |
| `__version__` | 新增模块级常量 = `"5.9.16"` | 可 `getattr(F, "__version__")` 程序化校验 |

**文件与数据变更**：

- **`cli.py` 新增**：原 `football_calc.py` 的 `__main__` 块（1423 行 ≈ 主模块 25% 体量）全部迁出。
  `python football_calc.py <args>` **仍可用**（内部转发到 `cli.main()`）。
- **`--json` 现为纯 JSON**：与 `--backtest-json` 一样前置到横幅之前并立即退出；
  两个 `if __name__` 块已合并为一（旧版 stdout = 横幅 + JSON + 熔断器演示）。
- **数据集列名**：`o1h/o1d/o1a/o2h/o2d/o2a` → **`spf_h/spf_d/spf_a/rq_h/rq_d/rq_a`**
  （旧名像"初盘/终盘"，实为胜平负盘 / 让球盘；loader 与 `merge_validate.py` 同时兼容新旧名）。
- **`triple_dataset` 的 `model` 列** → **`model_legacy_v2_9`**（旧版 v2.9.x 产物，
  与当前模型平均差 15.4pp；`calibrate_w.py` / `cv_calibrate.py` / `diagnose_model.py`
  已在加载处加键名兼容映射，分析代码无需改动）。

自测 **89 项全 PASS**、`--test` EXIT=0（失败即 EXIT=1）；新增守卫 G75–G83（+G76b）。

## 6. 数据源与可靠性速查

**优先级（国内优先）**：中国体彩网(A) → 懂球帝(B) → 直播吧(B) → 新浪体育(B) → 网易体育(B) → 500赛事网(B) → 虎扑(C) → 彩客网(C) → 兜底：Transfermarkt / FBref / Understat(A)、FotMob / Flashscore(B)。

| 等级 | 标签 | 来源 | 处理 |
|------|------|------|------|
| A | 官方/权威 | 体彩官网、联赛官网、Transfermarkt、FBref、Understat | 可直接采用 |
| B | 主流媒体 | 懂球帝、直播吧、新浪/网易体育、FotMob | 采用；关键项交叉验证 |
| C | 自媒体/聚合 | 虎扑贴、彩客、内容农场 | 仅作线索，必须验证 |
| D | 待核实 | 单一来源、转载、无出处 | 标注「待核实」，不作决策依据 |

**关键数据规则**：转会/阵容/伤停需 **≥2 个不同 A/B 级来源**印证才算可信；只有 1 个 → 标「待核实」；只有 C/D → 不采用。

---

## 7. 阈值与触发条件速查

| 项目 | 阈值/规则 |
|------|----------|
| 输入校验硬阻断 | 赔率缺失/≤1.0/隐含概率和<1.0，或联赛名完全无法识别 → **主函数直接抛错中止**（`ValueError` / `LeagueNotFoundError`）；`validate_user_input` 对应 `blocking=True` |
| 星级门槛（v5.9.16） | `edge = max(1X2 概率) − 1/3`：**≥0.28 → ⭐⭐⭐**；**≥0.16 → ⭐⭐**；否则 ⭐ |
| 赔率合理性 | 隐含概率和正常约 1.05–1.35；<1.0 或 >1.6 判为疑似填错 |
| 极端赔率陷阱 | 任一赔率 ≤1.15 → 触发降权（1.05 修饰 −0.30 / 1.10 −0.22 / 1.13 −0.15 / 1.15 −0.10） |
| 市场预期反向 | 某方看好度 >75%（或一方 <1.50、另一方 >2.50）→ 降权，优先看反方向 |
| 赛季初期偏差 | 德甲+8% / 法甲+6% / 英超+5% / 西甲+4%（前6轮）；开季总进球约 +10% |
| 星级修正 | 三清单每触发 1 项降 1 级，最高降 3 级 |
| 熔断（单场） | 同一场连续失败 **3 次** → 跳过该场，改用离线基线 |
| 熔断（全局） | 连续跳过 **5 场** → 暂停整批并提示网络异常 |
| 置信度分级 | ⭐⭐⭐ 基本面+市场一致且有情报 / ⭐⭐ 单方支撑 / ⭐ 分歧大或缺数据 / ⚠️ 已跳过 |
| 离线模式 | 35 联赛内置基线；精度约 80%（推导见 SKILL.md §13）；星级自动降 1 级 |

---

## 8. 代码示例

### 8.1 环境准备

```python
import sys
sys.path.insert(0, r"~\.workbuddy\skills\football-analysis")
from football_calc import (
    calc_1X2_probabilities, calc_season_goals, get_baseline,
    run_prematch_checklist, validate_user_input,
    calc_xg_advantage, manager_bounce_factor, rest_days_factor,
    get_data_sources, rate_data_reliability, verify_transfer_claim,
    handle_error, NetworkError, get_status,
)
```

### 8.2 示例：单场完整分析（含 Option B 四维）

```python
r = calc_1X2_probabilities(
    league="英超",
    odds_home=2.10, odds_draw=3.50, odds_away=3.20,
    season_phase="中期",
    home_form=7.0, away_form=8.0,
    home_home_goals_avg=1.8, away_away_goals_avg=1.6,
    xg_home=1.85, xg_away=1.65,          # 主队略占 xG 优势
    motivation_type_home="top4",
    motivation_type_away="title",
    rest_days_home=5, rest_days_away=3,  # 客队赛程更密
    games_under_new_manager_away=1,      # 客队新帅首场，+0.08 反弹
)
print(f"主胜 {r['home_win']:.1%} / 平 {r['draw']:.1%} / 客胜 {r['away_win']:.1%}")
print("预期总进球", r["expected_goals"], "星级", r["star"])
print("差距建议", r["rec_handicap"])
```

### 8.3 示例：赛前必查三清单

> ⚠️ **`chk` 必须传给 `calc_1X2_probabilities(..., checklist_result=chk)` 才会生效。**
> 只 print 不传 = 三清单的降权/降级**完全不参与**概率计算（P0-4b）。
> 且注意：被降权方是**偏好方本身**（触发极端赔率陷阱时压低偏好方，而非砍低偏好方）。

```python
chk = run_prematch_checklist(
    odds_home=1.05, odds_draw=11.0, odds_away=21.0,
    league="德甲", current_round=2,
)
print("触发", chk["traps_count"], "项；星级修正", chk["star_modifier"])
print(chk["combined_action"])
print("降权量：", chk["final_odds_adjustment"])   # {'home': 0.63, 'away': 0.0} → 降主队

# ✅ 必须回传给主计算函数，降权才真正生效
r = calc_1X2_probabilities(
    league="德甲", odds_home=1.05, odds_draw=11.0, odds_away=21.0,
    home_form=8.0, away_form=4.0,
    checklist_result=chk,          # ← 关键：漏掉这一行 = 风控失效
)
# 拜仁 1.05/11/21 实测：不传 主60.1% 星*** → 传 主28.6% 星*
```


### 8.4 示例：输入校验（阻断式）

```python
v = validate_user_input(league="英格兰超级联赛",
                        odds_home=1.08, odds_draw=9.0, odds_away=19.0)
if v["blocking"]:
    print(v["user_message"])   # 把这段话发给用户，等确认后再分析
print("解析后的联赛：", v["resolved_league"], "（匹配方式：", v["league_match_type"], "）")
```

### 8.5 示例：联赛基线与预期进球

```python
print(get_baseline("挪超"))              # {'avg_goals': 3.18, 'home': 0.49, ...}
print(calc_season_goals("德甲", "开季")) # 3.56（3.24 × 1.10）
print(calc_season_goals("意甲", "中期")) # 2.25（2.56 × 0.88）
```

### 8.6 示例：数据源与可靠性

```python
print([s["name"] for s in get_data_sources("china")][:3])   # 国内源优先
print(rate_data_reliability("懂球帝")["tier"])              # B
print(verify_transfer_claim("某球员转会X队",
      sources=["懂球帝", "直播吧"])["verified"])            # True（2 个 B 级源）
```

### 8.7 示例：错误处理与熔断

```python
d = handle_error(NetworkError("503"), key="match_002")
print(d["recovery"], "| 剩余重试", d.get("retries_left"))   # 切离线基线 | 剩余 2
print(get_status())   # 查看全局跳过计数与已覆盖联赛
```

### 8.8 命令行用法

```powershell
chcp 65001
python cli.py                                             # 演示 3 个案例（+熔断器自检）
python cli.py --test                                      # 89 项自测 + 三清单 + OptionB + 校验 + 熔断 + 78 条回归守卫
python cli.py --json                                      # 纯 JSON（无横幅/无演示，可直接 json.loads）
python cli.py --backtest                                  # 校准回测报告（默认走随包 316 场真实数据集）
python cli.py --backtest-json                             # 结构化回测导出（JSON，v5.9.5/F-3）
python cli.py --score 0.55,0.25,0.20 2-1                  # 单场打分（概率, 实际比分）
python cli.py --clv-file data.csv --clv-book Pinnacle     # 真实 CLV（开盘/收盘赔率，v5.9.10）
python cli.py --fit-dc-file ./E0 --dc-half-life 180       # 真实多赛季逐场 → 衰减 DC（v5.9.11）
python cli.py --dc-analyze ./E0 "Man City" "Liverpool" --dc-weight 0.3   # 真实 DC 重算 λ 接入生产引擎（v5.9.12）
python cli.py --xg-form   references/xg_dataset/EPL_xg_all.csv Arsenal     # 球队滚动 xG（v5.9.13）
python cli.py --xg-analyze references/xg_dataset/EPL_xg_all.csv Arsenal Chelsea   # 真实 xG 注入生产引擎（v5.9.13）
```

> 路径按实际安装位置调整；Windows 下若 `python` 不可用改用完整路径。

### 8.9 推荐调用顺序（一次完整赛前分析）

```python
# 1) 先校验输入 —— 有硬错误就先停下问用户
v = validate_user_input(league="英超", odds_home=2.10, odds_draw=3.50, odds_away=3.20)
if v["blocking"]:
    raise SystemExit(v["user_message"])

# 2) 跑三清单 —— 得到降权量与星级修正
chk = run_prematch_checklist(2.10, 3.50, 3.20, league="英超", current_round=8)

# 3) 主计算 —— 叠加情报与 Option B 四维
#    ⚠️ 必须传 checklist_result=chk，否则第 2 步的降权/降级不会生效（P0-4b）
r = calc_1X2_probabilities(
    league="英超", odds_home=2.10, odds_draw=3.50, odds_away=3.20,
    home_form=7.0, away_form=7.5, xg_home=1.80, xg_away=1.60,
    rest_days_home=6, rest_days_away=3,
    checklist_result=chk,          # ← 关键：漏掉这一行 = 三清单白跑
)

# 4) 直接使用 r 的输出（降权与星级降级已在函数内部完成，无需再手工叠加）
print(f"主{r['home_win']:.1%} 平{r['draw']:.1%} 客{r['away_win']:.1%}"
      f" | 预期进球 {r['expected_goals']} | 星级 {r['star']} | {r['confidence']}")
if r["warnings"]:
    for w in r["warnings"]:
        print("⚠️", w)
```


---

> 本文件是 football-analysis 技能的数据/函数集中索引，仅供分析参考。
