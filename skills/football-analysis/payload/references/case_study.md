# 完整案例：英超中游对决 端到端分析

> 一场虚构但对齐真实盘口的案例，**全部数字为 v5.9.0 真实运行输出**（非手写示意）。
> 跟着跑一遍 = 掌握模型的完整用法。所有输出不构成投入建议。

## 场景设定

英超第 20 轮，中游对决：主队状态平稳（近 10 场 form 7.0），客队状态稍好（form 7.5）。
赛事官方赔率：**主胜 2.10 / 平 3.50 / 客胜 3.20**。

---

## Step 1：赛前三清单

```python
from football_calc import run_prematch_checklist
chk = run_prematch_checklist(2.10, 3.50, 3.20, league="英超")
print(chk["traps_triggered"], chk["recommendation"])
```

真实输出：

```
[] 三清单全部通过，建议正常分析
```

解读：赔率无极端值（都 > 1.15）、无公众大热数据、非赛季前 6 轮 → 无陷阱触发，
`star_modifier = 0`，正常进入主计算。**若是拜仁 1.05/11/21 那种盘口，这里就会触发降权**（见 SKILL.md 示例 2）。

## Step 2：主计算

```python
from football_calc import calc_1X2_probabilities
r = calc_1X2_probabilities(
    league="英超", odds_home=2.10, odds_draw=3.50, odds_away=3.20,
    home_form=7.0, away_form=7.5,
    checklist_result=chk,                      # 三清单回传
)
```

真实输出（关键字段）：

| 字段 | 值 | 解读 |
|------|-----|------|
| `home_win / draw / away_win` | **41.7% / 21.8% / 36.5%** | 三项概率，和=1 |
| `star` | `*` | 置信度一星（confidence=Low）：form 数据单薄 |
| `expected_goals` | 3.318 | 预期总进球（英超基线 3.02 + 对攻修正） |
| `totals_2_5` | over 64.4% / under 35.6% | 大小球 2.5 线 |
| `btts` | yes 65.5% / no 34.5% | 双方进球 |
| `handicap_prob`（平手盘） | 主 41.6% / push 23.0% / 客 35.4% | 让球盘覆盖概率 |
| `rec_handicap` | "Level matchup: AH value limited (matrix 42%/35%)" | 平手盘价值有限提示 |

模型最可能比分（返回字段 `top_scorelines`，真实输出）：

```
1-1  10.0%   2-1  8.6%   1-2  7.9%
2-2   6.8%   1-0  6.2%   0-1  5.7%
```

让球/大小球/BTTS 全部由比分矩阵积分而来，不独立建模——所以它们与 1X2
概率天然自洽（本例：主胜 41.7% ≈ 平手盘主队覆盖 41.6%），不会互相矛盾。

## Step 3：价值层——模型 vs 市场分歧（v5.9.0）

```python
from football_calc import league_signal_tier, value_bet_ev, fractional_kelly
print(league_signal_tier("英超"))
probs = {"home": r["home_win"], "draw": r["draw"], "away": r["away_win"]}
odds  = {"home": 2.10, "draw": 3.50, "away": 3.20}
print(value_bet_ev(probs, odds))
print(fractional_kelly(probs, odds))
```

真实输出：

```
tier=A  gain=-0.0267   队伍级统计信号强, 模型概率可与市场分歧
ev     = {home: -12.4%, draw: -23.7%, away: +16.7%}   best=away
deviation = 0.0492
market_probs = {home: 44.3%, draw: 26.6%, away: 29.1%}   (去水)
kelly  = {home: 0, draw: 0, away: 1.89%}
```

**逐步解读（这是案例的核心）**：

1. **市场怎么定价**：去水后市场认为主胜 44.3% / 客胜 29.1%
2. **模型怎么看**：主 41.7%（差 -2.6pp）/ 客 36.5%（**差 +7.4pp**）——模型认为客队被显著低估
3. **分歧可信吗**：deviation=4.9pp。英超是 A 档联赛（三季实测：队伍级统计信号强），
   模型的 form/xg 信号有一定可信度；但 7.4pp 仍接近模型误差带边缘 → **分歧真实但不坚定**
4. **EV**：客胜 期望值 = 36.5% × 3.20 − 1 = **+16.7%**，其余两方向均为负
5. **分配**：1/4 Kelly = 1.89% 本金（满 Kelly 本应 7.6%，分数化后仅 1.9%——
   误差带不确定性必须用分配吸收）

若同样的分歧出现在**意乙/苏冠（C 档）**，结论完全不同：统计信号实测为负，
该 期望值 视为模型噪声，不投入。**这就是信号分级存在的意义。**

## Step 4：赛后复盘

```python
from football_calc import score_prediction
sc = score_prediction(r, actual_home_goals=1, actual_away_goals=2)
print(sc["rps"], sc["brier"], sc["log_loss"])
```

假设客队 2-1 取胜：模型押的方向对了，但看 RPS 而非"中没中"——
RPS 衡量整条概率分布的质量，单场命中/不中不说明任何问题。

## 本案例体现的模型哲学

1. **赔率是锚，不是敌人**：P4 回测证明市场领先一切纯统计基线约 0.09 RPS；
   模型的价值只在寻找分歧，且分歧要过误差带闸门
2. **一切下游盘口由比分矩阵推导**：让球/大小球/BTTS/半全场自洽，不会互相矛盾
3. **不确定性用分配管理吸收**：星级、置信度、分数 Kelly 是同一件事的三个层面
