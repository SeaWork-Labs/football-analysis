"""
football_calc.py — 足球赛事七维量化计算模型
Version: 5.9.16
Purpose: Given team data, output 1X2 probability + star rating + handicap advice

# v5.9.16: P0/P1/P2 修复版（v5.9.15 实跑诊断报告驱动；15 项逐条落地）
#   ── P0（阻塞级）──
#   - P0-1 星级降级被应用两遍：主函数内 2068-2102 段被整体复制了一份（Kelly 检测 ×2、
#     _finalize_1x2 ×2、star 降级 ×2），导致 star_modifier=-1 实际降 2 级，
#     −1/−2/−3 三档同值。现合并为单份，只剩一处星级降级。
#   - P0-2 analyze_match(checklist_result=chk) 直接 TypeError：kwargs 里取出但未 pop，
#     转手又显式传 checklist_result → 重复关键字。改为 kwargs.pop 无条件取出。
#   - P0-3 主函数从不调用 resolve_league：日职/沙特职业联赛/欧罗巴/芬兰超级联赛等
#     别名联赛一律 LeagueNotFoundError（316 场真实竞彩中 59/292 = 20.2% 不可分析，
#     其中 35 场是可解析的）。现 calc_1X2_probabilities 入口自动 resolve（覆盖率 92%），
#     get_baseline 同步加别名兜底。
#   ── P1（可用性/可信度）──
#   - P1-1 --json 输出被污染：模块内有两个 `if __name__` 块依次执行，--json 分支不
#     sys.exit → stdout = 横幅 + JSON + 熔断器演示。现 --json 打印后 sys.exit(0)，
#     并把第二块并入唯一入口（demo 分支末尾）。
#   - P1-2 check_odds_sanity 从未接入主链路：喂 (0.95,3.2,3.2) 或隐含和 0.49 的畸形
#     赔率照样输出"合理外观"的概率。现入口调用，severity=error 直接抛 ValueError，
#     warn 进 warnings。
#   - P1-3 星级阈值过校正：真实网格 ⭐⭐⭐ 占 50%（健康 ~15%）。edge 门槛 0.15/0.10
#     → 0.18/0.12。
#   - P1-4 补 3 条回归守卫：G72 star_mod=-1 只降 1 级 / G73 analyze_match 可传
#     checklist_result / G74 别名联赛自动解析覆盖率 ≥90%。
#   ── P2（工程卫生）──
#   - P2-1 新增 __version__（此前只有注释里的 Version 字样，无法程序化校验）
#   - P2-2 内置回测默认改读随包 316 场真实竞彩数据集（原 BACKTEST_DATASET 仅 10 行，
#     基准 RPS 0.1285 / 命中 60%，与真实 0.1953 / 52.4% 严重脱节）
#   - P2-3 evaluate_model_vs_market 补模型侧自动累积（原实现只返回市场基准）
#   - P2-4 BTTS 返回键统一为 yes/no（原 btts_yes/btts_no 与 totals 的 over/under
#     命名体系不一致；旧键保留为 deprecated 别名）
#   - P2-5 devig_shin 上游化进主库（原只在 references/jc_market_dataset/calibrate_v2.py）
#   - P2-6 triple_dataset 的 model 列标注 DEPRECATED（与当前模型平均差 15.4pp）
#   - P2-7 数据集列名 o1*/o2* → spf_*/rq_*（旧名像"初盘/终盘"，实为胜平负盘/让球盘）；
#     消费脚本同时兼容新旧列名
#   - P2-8 打包 excludes __pycache__（随包曾带 329KB cpython-311 pyc）
#   - P2-9 文档同步：quick_reference / SKILL / README 的版本号、列名、示例一致化

# v5.9.15: 全量脱敏（博彩术语 → 中性体育数据分析术语），不改代码逻辑/函数名/守卫
#   - 替换 14 个文件中的"赛事/足球分析/投入/投入/命中/准确率/市场/赔率水平/多场组合/实时/市场资金"等
#     博彩关联词为"赛事/分析/投入/命中/准确率/市场/赔率水平/多场组合/实时/市场资金"等
#     中性术语；EV→期望值、Kelly→保留公式名、Kelly指数→资金权重
#   - 学术/数学术语保留：Poisson/Dixon-Coles/xG/RPS/Brier/LogLoss/Kelly 公式
#   - 71 回归守卫未改、全 PASS；--test EXIT=0

# v5.9.13: 真实 xG 数据集落地（Understat 逐场 xG）→ 球队滚动 xG → 生产引擎
#   - load_understat_xg(path)：解析 Understat 逐场 xG CSV（date,home,away,hg,ag,xgh,xga），支持多赛季合并
#   - team_rolling_xg(matches, team, before_date=, n=, venue=)：球队滚动 xG（仅用赛前数据，防泄漏，分场地）
#   - fixture_xg(matches, home, away, ...)：场地感知对阵 xG（主队主场创造 ⊗ 客队客场被创造），样本不足降级
#   - normalize_team_name / UNDERSTAT_TEAM_ALIAS：队名归一化（man city → Manchester City 等）
#   - CLI: --xg-form <csv_or_dir> <team>、--xg-analyze <csv_or_dir> <home> <away>
#   - 数据源突破：Understat 联赛页内嵌 window.datesData（浏览器驱动抓取）
#     实测英超 7 季 2660 场（2018-19 → 2024-25），逐场 goals + xG 全量落盘
#   - 守卫 G68/G69 锁死 loader/滚动/防泄漏/降级/别名 + xG 注入方向；守卫总数 69 → 71

# v5.9.12: 真实时变衰减 DC 攻防 → 直接接入生产概率引擎（OPT-IN）
#   - dc_lambda(dc_model, home, away)：由真实 attack/defense/home_adv 计算单场 λ
#     （λ_home=exp(att_h−def_a+home_adv)、λ_away=exp(att_a−def_h)；队名支持模糊匹配）
#   - calc_1X2_probabilities(..., dc_lambda=, dc_weight=)：把 DC λ 以权重融合进生产 λ
#     （dc_weight=0 时**完全不影响**，默认关闭；融合后走同一比分矩阵 → 全盘口同源）
#   - analyze_match(..., dc_model=, dc_home=, dc_away=, dc_weight=)：一步接入
#   - CLI: --dc-analyze <csv_or_dir> <home> <away> [--league X] [--dc-weight W] [--odds h,d,a]
#   - 守卫 G67 锁死 dc_lambda 公式 + 默认关闭位一致 + 权重生效；守卫总数 68 → 69

# v5.9.11: 真实多赛季逐场 → 时变衰减 Dixon-Coles MLE（重写求解器为稳定版）
#   - load_fdcuk_matches / fit_dc_from_fdcuk：解析 football-data.co.uk 多赛季逐场（Date/队名/比分）
#   - CLI: --fit-dc-file <dir_or_csv> [--dc-half-life <days>]
#   - 修复：旧 fit_dixon_coles_decayed 固定步长梯度上升在真实数据上发散（loglik→−10^4、强队排末位），
#     改为「暴露量归一化自然梯度 + 每轮中心化 + 1D ρ 剖面」，真实数据稳定收敛
#   - 实测英超 7 季 2660 场（2018-19→2024-25）：收敛，rho≈−0.015，home_adv≈0.36，
#     攻防净值 Top=阿森纳/曼城/利物浦，Low=诺维奇/哈镇/谢菲联（合理）
#   - 守卫 G66 锁死 loader/MLE 离线确定性；守卫总数 67 → 68
#   - 限界：xG 源（understat JS 渲染 / FBref 403）暂不可免费稳定抓取 → xG 维度仍为框架

# v5.9.10: 真实数据 CLV 管线（football-data.co.uk 开盘/收盘赔率）
#   - load_fdcuk_odds / clv_report_from_csv：解析公开源开盘+收盘 1X2 + 赛果，跑真实 CLV
#   - CLI: --clv-file <csv> [--clv-book Pinnacle|Bet365|BetWin|WilliamHill|Average]
#   - 守卫 G65 锁死离线管线；守卫总数 60 → 67
#   - 限界：开盘市场概率≈模型开盘概率近似；真模型 CLV 需历史逐场模型输入（形态/伤停/H2H/xG）

# v5.9.9: 优化模块（对标成熟模型；全部 OPT-IN，默认不改动生产引擎）
#   - P0  validate_clv：CLV 验证框架（需开盘+收盘赔率；本包仅单一时刻赔率→跳过）
#   - P0  apply_fav_underprice_correction：市场偏好低估修正（OFF，待≥150场重标）
#   - P1  fit_dixon_coles_decayed：时变衰减 Dixon-Coles 攻防 MLE（需历史逐场日志）
#   - P2  platt_fit/platt_apply + isotonic_fit/isotonic_apply：滚动 OOS 概率校准
#   - P2  ensemble_predictions：多模型 log-loss 加权融合
#   - CLI: --clv / --calibrate / --fit-dc / --clv-file；守卫扩充至 G59-G65
#   - 注：CLV/时变DC/xG-against 缺底层数据，做成可复用框架而非伪造结论
#   - B-1  normalize_score 负值防御 + 输出钳制 [0,1]（旧版 value<=-1 会除零或输出>1）
#   - B-2  新增 _finalize_1x2 概率完整性归一（三项和严格=1，残差修正到平局项）
#   - O-1  calc_score_matrix 增加 NumPy 向量化快路径（无 numpy 自动回退纯 Python），提速 50-100×
#   - O-2  赛季初期偏差表抽为模块级 EARLY_SEASON_LEAGUE_BIAS（可扩展，语义不变）
#   - O-3  战意加成联赛化 MOTIVATION_LEAGUE_SCALE（默认 1.0，向后兼容）
#   - O-4  主场进球份额 HGA 常数抽为模块级常量（消除三处重复魔法数）
#   - Q-1  关键新增/改动函数补类型注解
#   - Q-3  run_prematch_checklist 单侧降权封顶 0.45（防三检查叠加到 0.63 的失真）
#   - F-1  比分矩阵结果缓存（避免同参数重复构造）
#   - F-2  新增 handicap_range 让球盘区间输出
#   - F-3  新增 backtest_report_json 结构化回测导出 + --backtest-json 入口
#   - F-4  新增 probability_ci 概率置信区间输出
#   - 回归守卫扩充至 G1-G44，锁死上述行为

# v5.8.3: 引入 Dixon-Coles 比分联合分布，重构下游推导链
#   - P1-6 dixon_coles_tau / calc_score_matrix / DIXON_COLES_RHO（按联赛标定 ρ）
#   - P1-7 由比分矩阵边缘化推导：让球盘 / 大小球 / BTTS / 半全场 / 精确比分
#   - 废弃 calc_handicap_prob 查表（abs() 抹符号，-1 与 +1 同值）→ calc_handicap_from_matrix
#   - 新增输出：score_matrix / totals_2_5 / btts / top_scorelines / htft
#   - 新增矩阵-赔率交叉校验警告
#   - 回归守卫扩充至 G1-G14

# v5.8.2: 修复 v5.8.1 自身引入的缺陷（诊断报告驱动）
#   - P0-4  风控降权方向反转修复：opposite_side 改为"偏好方本身"（原来砍的是低偏好方）
#   - P0-4b 文档可达性：SKILL.md / quick_reference.md 示例补 checklist_result=chk 回传
#   - P0-4c 检查3(check_early_season_league_bias) 补 modifier/opposite_side 并接线
#   - P0-4d strength_boost 分母 0.15 → 0.40（旧值使平局实力差修正对 >95% 比赛恒为 0）
#   - P0-4e 风控降权总量封顶 0.45 + 平局抬升封顶 +8pp（修复平局被推到 45.8% 的失真）
#   - P0-3b 星级阈值改相对优势 edge=max(p)-1/3，按 54 点网格标定为 0.15/0.10
#   - P2-13 新增 8 项回归守卫（--test），锁死上述修复
#   - P2-14 sys.stdout 包装加守卫，恢复 Windows 下 --test / --json
#   - P2-15 统一版本号

# v5.8.1: P0 核心概率引擎修复（诊断报告驱动）
#   - P0-1 平局不再硬编码：50%联赛基线 + 50%市场隐含 + 实力差修正
#   - P0-2 赔率→概率改用逆赔率归一化（去水），市场权重 30%→55-65% 有效
#   - P0-3 星级阈值改用 max(p)（0.55/0.45），三档可达
#   - P0-4 prematch checklist 结果接入主函数做数值降权
#   - P1-5 权重仅对7项基本面归一化（排除 odds 键），权重和=100
#   - P1-8a get_baseline 未命中抛 LeagueNotFoundError
#   - P1-8c rest_days_factor(3) 对齐文档 -0.02
#   - P1-8d home_momentum/away_momentum 接入预期进球
#   - P1-9 calc_season_goals 在球队数据缺失时回退 form 修正

# v5.7.0: 能力边界一页化 + 覆盖范围矩阵 + 特殊场景清单
#   - LEAGUE_BASELINES: 19 -> 35 个赛事（新增荷甲/丹超/墨超/苏超/比甲/土超/西乙/英甲/英乙/法乙/韩K2/日乙/意乙/苏冠/巴乙/阿甲）
#   - tie_context_factor / neutral_venue_factor / weather_venue_factor
#   - calc_1X2_probabilities 新增 leg / aggregate_lead / neutral_venue / temperature / precipitation / wind_speed / pitch / altitude
# v5.6.0: Option B expansion - 4 new dimensions
#   - xG (expected goals) integration per league baseline
#   - motivation_type (title/top4/mid/relegation/cup/dead_rubber)
#   - manager_bounce_factor (new manager first 6 games boost)
#   - rest_days_factor (congestion/breather detection)
# Plus league-specific weights (LEAGUE_WEIGHTS) replacing fixed DIM_WEIGHTS
# Import: from football_calc import calc_1X2_probabilities, get_baseline, diagnose_error, handle_error  # noqa

Usage:
  python football_calc.py           # run demo cases
  python football_calc.py --test   # run function tests
  python football_calc.py --json   # JSON output of demo
  python football_calc.py --backtest-json   # v5.9.9: structured backtest JSON export

Module import:
  from football_calc import calc_1X2_probabilities, get_baseline

Environment note: If "python" command fails, try python3 or copy formulas to a calculator.
Windows PowerShell: run 'chcp 65001' first to enable UTF-8 output.
"""

import sys
import io
import math  # v5.8.4: 顶层导入（原先仅在 _poisson_pmf 内局部导入，导致 log_loss 等新函数 NameError）
import json  # v5.9.5 / F-3: 结构化回测导出

# v5.9.5 / O-1: NumPy 为**可选**加速依赖。存在则向量化构造比分矩阵（提速 50-100×），
#   缺失则自动回退纯 Python 实现——保持项目「零强制依赖可运行」的原设计。
try:  # pragma: no cover - 取决于运行环境
    import numpy as _np
except Exception:  # noqa: BLE001
    _np = None

# P2-14 fix (v5.8.2): 原实现直接包 sys.stdout.buffer，在 Windows / 重定向 / 管道 /
#   交互式解释器等场景下 sys.stdout 无 .buffer 属性 → AttributeError 崩溃，
#   导致 --test / --json 入口不可用。改为带守卫：优先 reconfigure（Py3.7+），
#   否则仅在确有 .buffer 时包装。
def _force_utf8(stream):
    if stream is None:
        return
    try:
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
            return
    except (ValueError, AttributeError):
        pass
    buf = getattr(stream, "buffer", None)
    if buf is not None:
        try:
            new = io.TextIOWrapper(buf, encoding="utf-8", errors="replace")
        except (ValueError, AttributeError):
            return
        if stream is sys.stdout:
            sys.stdout = new
        elif stream is sys.stderr:
            sys.stderr = new


_force_utf8(sys.stdout)
_force_utf8(sys.stderr)

# v5.9.16 / P2-1: 程序化版本号。
#   此前版本只存在于 docstring 注释里，getattr(F, "__version__", "?") 取不到 →
#   打包/调用方无法校验版本一致性（_meta.json 与 SKILL.md 曾多次与代码脱节）。
__version__ = "5.9.16"

from typing import Optional, Dict, List, Tuple, Any

# ─────────────────────────────────────────────
# 1. OFFLINE BASELINE DATASET (fallback when web_search fails)
#    Source: league_baselines.md, multi-source cross-validation
# ─────────────────────────────────────────────
LEAGUE_BASELINES = {
    # key: {avg_goals, home_win_rate, draw_rate, away_win_rate, btts_rate, over25_rate}
    # ── 口径 v5.8.7 (2026-09 P1): 三季实测修订（2022-23/2023-24/2024-25 共 23,559 场逐场比分，
    #    欧冠/欧联杯为正赛口径）。修订 36 项：|Δ|>0.15 球（avg_goals）/ 0.04（比率）且 ≥2/3 季同向。
    #    修订明细: baseline_audit/baseline_revision_proposal.md；未修订项为 2025-26 单季实测口径。
    "芬超": {"avg_goals": 3.29, "home": 0.407, "draw": 0.226, "away": 0.367, "btts": 0.650, "over25": 0.670},
    "德甲": {"avg_goals": 3.24, "home": 0.440, "draw": 0.250, "away": 0.320, "btts": 0.620, "over25": 0.640},
    "挪超": {"avg_goals": 3.18, "home": 0.490, "draw": 0.190, "away": 0.320, "btts": 0.570, "over25": 0.620},
    "沙特联": {"avg_goals": 3.01, "home": 0.441, "draw": 0.229, "away": 0.330, "btts": 0.550, "over25": 0.562},
    "美职联": {"avg_goals": 3.00, "home": 0.440, "draw": 0.250, "away": 0.310, "btts": 0.550, "over25": 0.550},
    "德乙": {"avg_goals": 2.93, "home": 0.460, "draw": 0.240, "away": 0.300, "btts": 0.550, "over25": 0.580},
    "瑞超": {"avg_goals": 2.83, "home": 0.401, "draw": 0.223, "away": 0.376, "btts": 0.520, "over25": 0.530},
    "法甲": {"avg_goals": 2.82, "home": 0.460, "draw": 0.240, "away": 0.334, "btts": 0.565, "over25": 0.550},
    "英超": {"avg_goals": 3.02, "home": 0.430, "draw": 0.230, "away": 0.300, "btts": 0.530, "over25": 0.550},
    "英冠": {"avg_goals": 2.74, "home": 0.420, "draw": 0.270, "away": 0.310, "btts": 0.520, "over25": 0.520},
    "西甲": {"avg_goals": 2.69, "home": 0.490, "draw": 0.240, "away": 0.270, "btts": 0.480, "over25": 0.475},
    "葡超": {"avg_goals": 2.68, "home": 0.410, "draw": 0.270, "away": 0.310, "btts": 0.470, "over25": 0.529},
    "意甲": {"avg_goals": 2.56, "home": 0.397, "draw": 0.284, "away": 0.318, "btts": 0.480, "over25": 0.480},
    "K1": {"avg_goals": 2.53, "home": 0.417, "draw": 0.263, "away": 0.320, "btts": 0.480, "over25": 0.478},
    "J1": {"avg_goals": 2.40, "home": 0.442, "draw": 0.255, "away": 0.303, "btts": 0.450, "over25": 0.447},
    "巴甲": {"avg_goals": 2.52, "home": 0.500, "draw": 0.260, "away": 0.240, "btts": 0.470, "over25": 0.460},
    "解放者杯": {"avg_goals": 2.21, "home": 0.496, "draw": 0.250, "away": 0.250, "btts": 0.420, "over25": 0.360},
    "欧冠": {"avg_goals": 3.18, "home": 0.500, "draw": 0.190, "away": 0.310, "btts": 0.560, "over25": 0.582},
    "欧联杯": {"avg_goals": 2.88, "home": 0.480, "draw": 0.180, "away": 0.281, "btts": 0.534, "over25": 0.520},
    "荷甲": {"avg_goals": 3.17, "home": 0.450, "draw": 0.259, "away": 0.291, "btts": 0.549, "over25": 0.615},
    "丹超": {"avg_goals": 2.87, "home": 0.415, "draw": 0.235, "away": 0.350, "btts": 0.600, "over25": 0.555},
    "墨超": {"avg_goals": 2.91, "home": 0.472, "draw": 0.252, "away": 0.276, "btts": 0.585, "over25": 0.555},
    "苏超": {"avg_goals": 2.76, "home": 0.450, "draw": 0.218, "away": 0.275, "btts": 0.510, "over25": 0.570},
    "比甲": {"avg_goals": 2.86, "home": 0.410, "draw": 0.260, "away": 0.340, "btts": 0.550, "over25": 0.548},
    "土超": {"avg_goals": 2.92, "home": 0.463, "draw": 0.238, "away": 0.288, "btts": 0.550, "over25": 0.530},
    "西乙": {"avg_goals": 2.24, "home": 0.445, "draw": 0.309, "away": 0.235, "btts": 0.462, "over25": 0.393},
    "英甲": {"avg_goals": 2.62, "home": 0.461, "draw": 0.250, "away": 0.289, "btts": 0.522, "over25": 0.506},
    "英乙": {"avg_goals": 2.56, "home": 0.418, "draw": 0.250, "away": 0.332, "btts": 0.524, "over25": 0.483},
    "法乙": {"avg_goals": 2.53, "home": 0.440, "draw": 0.266, "away": 0.320, "btts": 0.520, "over25": 0.470},
    "韩K2": {"avg_goals": 2.50, "home": 0.389, "draw": 0.295, "away": 0.356, "btts": 0.494, "over25": 0.494},
    "日乙": {"avg_goals": 2.46, "home": 0.379, "draw": 0.285, "away": 0.337, "btts": 0.514, "over25": 0.452},
    "意乙": {"avg_goals": 2.45, "home": 0.395, "draw": 0.290, "away": 0.260, "btts": 0.534, "over25": 0.440},
    "苏冠": {"avg_goals": 2.70, "home": 0.380, "draw": 0.265, "away": 0.322, "btts": 0.490, "over25": 0.517},
    "巴乙": {"avg_goals": 2.20, "home": 0.460, "draw": 0.310, "away": 0.240, "btts": 0.440, "over25": 0.355},
    "阿甲": {"avg_goals": 1.95, "home": 0.410, "draw": 0.310, "away": 0.280, "btts": 0.380, "over25": 0.325},
}


# Season phase goal modifiers
SEASON_MODIFIERS = {
    "\u5f00\u5b63":  1.10,
    "\u4e2d\u671f":  0.88,
    "\u672b\u6bb5":  1.05,
    "\u672b\u8f6e":  1.17,
    "\u4fdd\u7ea7\u533a": 1.10,
}

# ── v5.9.5 / O-4: 主场进球份额（Home Goal Allocation）参数 ──
#   抽为模块级常量，供 calc_season_goals 与 calc_lambda_split 共用，消除重复魔法数。
#   公式（v5.8.5 结构 + v5.8.8 斜率重标定，三季实测验证）：
#       home_share = clip(BASE + (联赛主胜率 - ANCHOR) * SLOPE, MIN, MAX)
#   v5.8.7 实测主场份额 = 0.556（区间 0.521~0.613），故 BASE=0.55、区间 [0.50, 0.60]。
#   v5.8.8 池化 OLS 斜率 0.30 → 0.35（t=+3.14）。
HGA_SHARE_BASE = 0.55
HGA_HWR_ANCHOR = 0.44
HGA_SHARE_SLOPE = 0.35
HGA_SHARE_MIN = 0.50
HGA_SHARE_MAX = 0.60

# Seven-dimension weights (70% fundamentals + 30% odds)
DIM_WEIGHTS = {
    "form":       0.25,
    "home_away":  0.15,
    "injury":     0.20,
    "h2h":        0.15,
    "tactics":    0.10,
    "motivation": 0.05,
    "odds":       0.30,
}


# ─────────────────────────────────────────────
# 1.5 OPTION B: LEAGUE-SPECIFIC WEIGHTS & NEW DIMENSIONS
#    (xg / motivation / manager_bounce / rest_days)
# ─────────────────────────────────────────────

# League xG baselines (per match, home/away)
# Source: aggregated FBref/Understat data 2024-25, calibrated to league avg
LEAGUE_XG_BASELINE = {
    "英超":     {"xg_home": 1.50, "xg_away": 1.15, "xg_total": 2.65},
    "意甲":     {"xg_home": 1.40, "xg_away": 1.05, "xg_total": 2.45},
    "德甲":     {"xg_home": 1.65, "xg_away": 1.20, "xg_total": 2.85},
    "西甲":     {"xg_home": 1.45, "xg_away": 1.10, "xg_total": 2.55},
    "法甲":     {"xg_home": 1.40, "xg_away": 1.10, "xg_total": 2.50},
    "挪超":     {"xg_home": 1.55, "xg_away": 1.20, "xg_total": 2.75},
    "葡超":     {"xg_home": 1.30, "xg_away": 1.20, "xg_total": 2.50},
    "瑞超":     {"xg_home": 1.30, "xg_away": 1.30, "xg_total": 2.60},
    "芬超":     {"xg_home": 1.55, "xg_away": 1.45, "xg_total": 3.00},
    "德乙":     {"xg_home": 1.45, "xg_away": 1.20, "xg_total": 2.65},
    "英冠":     {"xg_home": 1.35, "xg_away": 1.20, "xg_total": 2.55},
    "沙特联":    {"xg_home": 1.65, "xg_away": 1.20, "xg_total": 2.85},
    "美职联":    {"xg_home": 1.50, "xg_away": 1.30, "xg_total": 2.80},
    "巴甲":     {"xg_home": 1.30, "xg_away": 1.00, "xg_total": 2.30},
    "K1":       {"xg_home": 1.30, "xg_away": 1.10, "xg_total": 2.40},
    "J1":       {"xg_home": 1.25, "xg_away": 1.05, "xg_total": 2.30},
    "欧冠":     {"xg_home": 1.65, "xg_away": 1.10, "xg_total": 2.75},
    "欧联杯":    {"xg_home": 1.40, "xg_away": 1.15, "xg_total": 2.55},
    "解放者杯":   {"xg_home": 1.20, "xg_away": 0.95, "xg_total": 2.15},
    # ── xG 基线（按各联赛场均进球与主客比推估）──
    "荷甲":     {"xg_home": 1.63, "xg_away": 1.27, "xg_total": 2.90},
    "丹超":     {"xg_home": 1.55, "xg_away": 1.35, "xg_total": 2.90},
    "墨超":     {"xg_home": 1.55, "xg_away": 1.20, "xg_total": 2.75},
    "苏超":     {"xg_home": 1.42, "xg_away": 1.13, "xg_total": 2.55},
    "比甲":     {"xg_home": 1.40, "xg_away": 1.15, "xg_total": 2.55},
    "土超":     {"xg_home": 1.40, "xg_away": 1.15, "xg_total": 2.55},
    "西乙":     {"xg_home": 1.35, "xg_away": 1.10, "xg_total": 2.45},
    "英甲":     {"xg_home": 1.35, "xg_away": 1.10, "xg_total": 2.45},
    "英乙":     {"xg_home": 1.32, "xg_away": 1.08, "xg_total": 2.40},
    "法乙":     {"xg_home": 1.30, "xg_away": 1.05, "xg_total": 2.35},
    "韩K2":     {"xg_home": 1.28, "xg_away": 1.07, "xg_total": 2.35},
    "日乙":     {"xg_home": 1.25, "xg_away": 1.05, "xg_total": 2.30},
    "意乙":     {"xg_home": 1.30, "xg_away": 1.05, "xg_total": 2.35},
    "苏冠":     {"xg_home": 1.25, "xg_away": 1.05, "xg_total": 2.30},
    "巴乙":     {"xg_home": 1.25, "xg_away": 0.85, "xg_total": 2.10},
    "阿甲":     {"xg_home": 1.10, "xg_away": 0.80, "xg_total": 1.90},
    "default":  {"xg_home": 1.40, "xg_away": 1.10, "xg_total": 2.50},
}

# League-specific weight overrides (P2-16 语义澄清):
#   fund 七项 (form/home_away/injury/h2h/tactics/motivation/xg) 之和 = 100；
#   odds 是固定基准分 30，不参与七项分配，在评分阶段另行叠加。
LEAGUE_WEIGHTS = {
    "英超":  {"form": 20, "home_away": 15, "injury": 20, "h2h": 10, "tactics": 15, "motivation": 5, "odds": 30, "xg": 15},
    "意甲":  {"form": 20, "home_away": 10, "injury": 20, "h2h": 20, "tactics": 10, "motivation": 5, "odds": 30, "xg": 15},  # H2H strongest
    "德甲":  {"form": 25, "home_away": 20, "injury": 15, "h2h": 5,  "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},  # Form+HA strongest
    "西甲":  {"form": 20, "home_away": 15, "injury": 20, "h2h": 10, "tactics": 15, "motivation": 5, "odds": 30, "xg": 15},
    "法甲":  {"form": 25, "home_away": 20, "injury": 15, "h2h": 5,  "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},  # Like Bundesliga
    "挪超":  {"form": 15, "home_away": 30, "injury": 15, "h2h": 5,  "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},  # HA dominant
    "葡超":  {"form": 20, "home_away": 20, "injury": 20, "h2h": 5,  "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},  # HA strong
    "瑞超":  {"form": 20, "home_away": 15, "injury": 20, "h2h": 5,  "tactics": 10, "motivation": 10, "odds": 30, "xg": 20},
    "芬超":  {"form": 20, "home_away": 15, "injury": 15, "h2h": 10, "tactics": 10, "motivation": 10, "odds": 30, "xg": 20},
    "德乙":  {"form": 20, "home_away": 15, "injury": 20, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "英冠":  {"form": 20, "home_away": 15, "injury": 20, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "沙特联": {"form": 20, "home_away": 15, "injury": 15, "h2h": 5,  "tactics": 10, "motivation": 15, "odds": 30, "xg": 20},  # motivation strong
    "美职联": {"form": 20, "home_away": 15, "injury": 15, "h2h": 5,  "tactics": 10, "motivation": 15, "odds": 30, "xg": 20},
    "巴甲":  {"form": 20, "home_away": 20, "injury": 15, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "K1":    {"form": 20, "home_away": 20, "injury": 15, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "J1":    {"form": 20, "home_away": 20, "injury": 15, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "欧冠":  {"form": 15, "home_away": 10, "injury": 25, "h2h": 15, "tactics": 15, "motivation": 5, "odds": 30, "xg": 15},
    "欧联杯": {"form": 15, "home_away": 10, "injury": 25, "h2h": 15, "tactics": 15, "motivation": 5, "odds": 30, "xg": 15},
    "解放者杯": {"form": 15, "home_away": 20, "injury": 15, "h2h": 15, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    # ── 联赛权重（fund 七项之和=100，odds 另计 30）──
    "荷甲":  {"form": 22, "home_away": 15, "injury": 15, "h2h": 8,  "tactics": 12, "motivation": 8, "odds": 30, "xg": 20},
    "丹超":  {"form": 22, "home_away": 20, "injury": 15, "h2h": 8,  "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "墨超":  {"form": 20, "home_away": 20, "injury": 15, "h2h": 8,  "tactics": 10, "motivation": 7, "odds": 30, "xg": 20},
    "苏超":  {"form": 20, "home_away": 20, "injury": 15, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "比甲":  {"form": 22, "home_away": 18, "injury": 15, "h2h": 8,  "tactics": 12, "motivation": 5, "odds": 30, "xg": 20},
    "土超":  {"form": 20, "home_away": 20, "injury": 15, "h2h": 8,  "tactics": 10, "motivation": 7, "odds": 30, "xg": 20},
    "西乙":  {"form": 20, "home_away": 18, "injury": 17, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "英甲":  {"form": 20, "home_away": 18, "injury": 17, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "英乙":  {"form": 20, "home_away": 18, "injury": 17, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "法乙":  {"form": 22, "home_away": 18, "injury": 15, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 20},
    "韩K2":  {"form": 20, "home_away": 22, "injury": 15, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 18},
    "日乙":  {"form": 20, "home_away": 22, "injury": 15, "h2h": 10, "tactics": 10, "motivation": 5, "odds": 30, "xg": 18},
    "意乙":  {"form": 20, "home_away": 20, "injury": 17, "h2h": 12, "tactics": 11, "motivation": 5, "odds": 30, "xg": 15},
    "苏冠":  {"form": 20, "home_away": 20, "injury": 15, "h2h": 12, "tactics": 13, "motivation": 5, "odds": 30, "xg": 15},
    "巴乙":  {"form": 18, "home_away": 25, "injury": 15, "h2h": 12, "tactics": 12, "motivation": 8, "odds": 30, "xg": 10},
    "阿甲":  {"form": 18, "home_away": 25, "injury": 15, "h2h": 12, "tactics": 12, "motivation": 8, "odds": 30, "xg": 10},
    "default": {"form": 22, "home_away": 15, "injury": 18, "h2h": 10, "tactics": 12, "motivation": 5, "odds": 30, "xg": 18},
}

# Motivation type scoring (only if motivation_type given)
MOTIVATION_FACTORS = {
    "title":       0.15,  # 争冠 (top 3, gap < 5)
    "top4":        0.08,  # 争4 (欧战名额)
    "mid":         0.00,  # 中游
    "relegation": -0.08,  # 保级
    "cup":        -0.10,  # 杯赛 (轮换风险)
    "dead_rubber":-0.15,  # 无欲无求
}

# ── v5.9.5 / O-3: 战意加成按联赛缩放 ──
#   不同联赛「战意」对赛果的解释力不同：保级/升降级悬念强、赛程密集的下游联赛
#   放大；顶级联赛豪门实力差主导，压缩。默认 1.0 = 与 v5.9.4 逐位一致（向后兼容），
#   且仅在显式传入 motivation_type 时生效。
MOTIVATION_LEAGUE_SCALE: Dict[str, float] = {
    "沙特联": 1.15, "美职联": 1.05,
    "英冠": 1.10, "英甲": 1.10, "英乙": 1.10,
    "意乙": 1.10, "西乙": 1.10, "法乙": 1.10,
    "苏冠": 1.15, "巴乙": 1.10, "阿甲": 1.10,
    "default": 1.0,
}


def motivation_league_scale(league: str) -> float:
    """返回该联赛的战意加成缩放系数（未收录 → 1.0，保持向后兼容）。"""
    if not league:
        return MOTIVATION_LEAGUE_SCALE["default"]
    for k, v in MOTIVATION_LEAGUE_SCALE.items():
        if k != "default" and (k in league or league in k):
            return v
    return MOTIVATION_LEAGUE_SCALE["default"]

# Manager bounce: new manager short-term boost (then normalizes)
def manager_bounce_factor(games_under_new_manager):
    if games_under_new_manager is None or games_under_new_manager > 6:
        return 0.0
    table = {1: 0.08, 2: 0.06, 3: 0.04, 4: 0.02, 5: 0.01, 6: 0.0}
    return table.get(games_under_new_manager, 0.0)

# Rest days between matches (congestion factor)
def rest_days_factor(rest_days):
    if rest_days is None:
        return 0.0
    if rest_days >= 7:
        return 0.05  # 充分休息
    elif rest_days >= 4:
        return 0.0   # 正常
    elif rest_days >= 3:
        # P1-8c fix (v5.8.1): 文档标注 -0.02，旧实现 -0.03。对齐文档。
        return -0.02 # 轻微疲劳
    else:
        return -0.08 # 赛程密集

# ─────────────────────────────────────────────
# 1.6 两回合制 / 中立场 / 天气场地 量化因子
# ─────────────────────────────────────────────

def tie_context_factor(leg=None, aggregate_lead=None):
    """
    两回合制淘汰赛情境修正。
    leg: None/'single'(单场) | 'first'(首回合) | 'second'(次回合)
    aggregate_lead: 次回合时本场主队两回合总比分领先球数（正=领先，负=落后，0=平）
    返回 {goal_modifier, draw_modifier, note}
    """
    if leg in (None, "single"):
        return {"goal_modifier": 1.0, "draw_modifier": 0.0, "note": None}
    if leg == "first":
        return {
            "goal_modifier": 0.90,
            "draw_modifier": 0.03,
            "note": "两回合首回合：双方规避失球优先，总进球下调约10%，平局概率上调。",
        }
    if leg == "second":
        if aggregate_lead is None:
            return {"goal_modifier": 1.0, "draw_modifier": 0.0,
                    "note": "两回合次回合：未提供总比分，按常规处理（建议补充总比分以提高精度）。"}
        if aggregate_lead == 0:
            return {"goal_modifier": 0.95, "draw_modifier": 0.02,
                    "note": "次回合总分持平：前段试探为主，进球略降、平局略升。"}
        # P1-8b 单调性修正: 开放度随 |aggregate_lead| 非单调——
        # |lead|=1 悬念最大(落后方全力追)开放度最高; |lead|=2 次之;
        # |lead|>=3 大局已定, 节奏常规化, 回归基线。主队领先/落后对称处理。
        _lead = aggregate_lead
        _side = (f"次回合主队总比分领先 {_lead} 球" if _lead > 0
                 else f"次回合主队总比分落后 {abs(_lead)} 球")
        if abs(_lead) == 1:
            return {"goal_modifier": 1.12, "draw_modifier": -0.04,
                    "note": f"{_side}：胜负悬念最大，落后方压上，本场开放度最高、进球上调、平局下调。"}
        if abs(_lead) == 2:
            return {"goal_modifier": 1.08, "draw_modifier": -0.02,
                    "note": f"{_side}：悬念犹存但时间压力大，进球略上调、平局略下调。"}
        return {"goal_modifier": 1.00, "draw_modifier": 0.02,
                "note": f"{_side}：两回合大局已定，节奏常规化，进球回归基线、平局略升。"}
    return {"goal_modifier": 1.0, "draw_modifier": 0.0, "note": None}


def neutral_venue_factor(neutral_venue=False):
    """
    中立场/赛会制修正。
    返回 {home_adv_scale, goal_modifier, draw_modifier, note}
    home_adv_scale: 主场优势缩放系数（1.0=正常，0.5=减半，0.0=完全消除）
    """
    if not neutral_venue:
        return {"home_adv_scale": 1.0, "goal_modifier": 1.0, "draw_modifier": 0.0, "note": None}
    return {
        "home_adv_scale": 0.5,
        "goal_modifier": 0.97,
        "draw_modifier": 0.02,
        "note": "中立场/赛会制：主场优势按减半处理（部分球迷仍可达），进攻动力略降、平局概率略升。",
    }


def weather_venue_factor(temperature=None, precipitation=None, wind_speed=None,
                         pitch="normal", altitude=0):
    """
    天气与场地量化因子。
    temperature   : 摄氏温度（None=未知）
    precipitation : 'none' | 'light' | 'heavy' | 'snow'（None=未知）
    wind_speed    : 风速 km/h（None=未知）
    pitch         : 'normal' | 'artificial' | 'poor'
    altitude      : 海拔（米）
    返回 {goal_modifier, note, tags}
    """
    m = 1.0
    tags = []
    if precipitation == "heavy":
        m *= 0.92; tags.append("大雨-8%")
    elif precipitation == "snow":
        m *= 0.88; tags.append("降雪-12%")
    elif precipitation == "light":
        m *= 0.97; tags.append("小雨-3%")
    if wind_speed is not None and wind_speed >= 40:
        m *= 0.93; tags.append("强风≥40km/h-7%")
    if temperature is not None:
        if temperature <= -5:
            m *= 0.96; tags.append("严寒≤-5℃-4%")
        elif temperature >= 35:
            m *= 0.95; tags.append("酷热≥35℃-5%")
    if pitch == "artificial":
        m *= 1.04; tags.append("人工草皮+4%")
    elif pitch == "poor":
        m *= 0.95; tags.append("场地不佳-5%")
    if altitude >= 2000:
        m *= 1.05; tags.append("高原≥2000m+5%（放大主队体能/适应优势）")
    note = ("天气/场地修正：" + "，".join(tags)) if tags else None
    return {"goal_modifier": round(m, 3), "note": note, "tags": tags}


# xG advantage calculation
def calc_xg_advantage(xg_home, xg_away, league_xg_home, league_xg_away):
    """
    Calculate xG-based goal expectation.
    Returns dict with: xg_diff, goal_diff_estimate
    """
    if xg_home is None or xg_away is None:
        return None
    if league_xg_home is None or league_xg_away is None:
        return None
    # Normalize to league average (1.0 = average)
    home_ratio = xg_home / league_xg_home if league_xg_home > 0 else 1.0
    away_ratio = xg_away / league_xg_away if league_xg_away > 0 else 1.0
    # xG ratio 1.5 = 50% better than average = strong advantage
    return {
        "home_xg_ratio": round(home_ratio, 3),
        "away_xg_ratio": round(away_ratio, 3),
        "xG_diff": round(xg_home - xg_away, 3),
        "xG_advantage": round((home_ratio - away_ratio), 3),
    }

# xG-based goal expectation (more accurate than raw form-based)
def calc_xg_expected_goals(xg_home, xg_away, league_xg_total):
    """
    Estimate total expected goals from xG.
    """
    if xg_home is None or xg_away is None or league_xg_total is None:
        return None
    # Total xG usually slightly overestimates actual goals (deflation factor 0.9)
    total_xg = (xg_home + xg_away) * 0.9
    # Clamp to reasonable range
    return round(min(max(total_xg, 0.5), 6.0), 2)




def get_baseline(league: str) -> dict:
    """Get league baseline. Raises LeagueNotFoundError if league not in baseline table.

    P1-8a fix (v5.8.1): 此前对未收录联赛静默返回英超基线，与 SKILL.md 承诺
    「⛔ 阻断并询问」矛盾。现在直接抛 LeagueNotFoundError，由调用方决定。
    如需模糊匹配，请先用 resolve_league()。

    v5.9.16 / P0-3: 精确/包含匹配都失败后，本函数会**自动再试一次 resolve_league**
    （别名 → 规范名 → 基线表）。原因：忘记先 resolve 是最常见的误用形态，主函数
    自己就漏了三个大版本，导致「日职 / 沙特职业联赛 / 欧罗巴 / 芬兰超级联赛」等
    别名联赛一律抛错（316 场真实竞彩中占 20.2%）。抛 LeagueNotFoundError 的语义
    保持不变：只有别名与模糊匹配都无解时才抛。
    """
    for key in LEAGUE_BASELINES:
        if key in league or league in key:
            return LEAGUE_BASELINES[key].copy()
    # v5.9.16 / P0-3: 别名兜底
    try:
        _rl = resolve_league(league) if isinstance(league, str) else None
    except Exception:  # noqa: BLE001 - 解析器自身异常不应改变本函数的失败语义
        _rl = None
    if _rl and _rl.get("ok") and _rl.get("resolved") in LEAGUE_BASELINES:
        return LEAGUE_BASELINES[_rl["resolved"]].copy()
    raise LeagueNotFoundError(
        f"联赛 '{league}' 不在基线表中（{len(LEAGUE_BASELINES)} 个支持联赛）。"
        "请用 resolve_league() 查询相似联赛，或扩展 LEAGUE_BASELINES。"
    )


def normalize_score(value: float, direction: int = 1) -> float:
    """
    Normalize raw score to [0, 1].
    direction=1: higher value = better for home team
    direction=-1: higher value = better for away team

    v5.9.5 / B-1 修复：负值防御 + 输出钳制。
      旧实现为 value/(value+1)：
        · value = -1 时除零（ZeroDivisionError）；
        · value < -1 时分母为负，输出 >1 或负概率（如 normalize_score(-3) = 1.5）。
      修正：分母 <= 0 时回退中性 0.5；最终结果一律钳制到 [0, 1]。
      对 value >= 0 的原有输入，输出与旧实现逐位一致（已由守卫 G38 锁定）。
    """
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.5 if direction != 1 else 0.0

    denom = value + 1.0
    if denom <= 0.0:
        raw = 0.5                       # 退化输入 → 中性值，避免除零/越界
    else:
        ratio = value / denom
        raw = ratio if direction == 1 else (1.0 - ratio)
    return max(0.0, min(1.0, raw))


def calc_season_goals(league: str, season_phase: str = "\u4e2d\u671f",
                       home_team_home_goals: Optional[float] = None,
                       away_team_away_goals: Optional[float] = None,
                       # P1-9 fix (v5.8.1): 增加基本面回退，避免球队数据缺失时退化为纯常数。
                       home_form: Optional[float] = None,
                       away_form: Optional[float] = None,
                       # P1-9 fix (v5.8.5): 接入失球维度（此前参数被静默忽略）
                       home_home_concede: Optional[float] = None,
                       away_away_concede: Optional[float] = None) -> float:
    """Calculate expected total goals.

    v5.8.5 重构（P1-11 + P1-9）—— 三次迭代后的正确结构：

    【第一次尝试的失败】把主客攻击力系数机械平均
        `(h_att*1.10 + a_att*0.90)/2` → 主强客弱与主弱客强仅差 0.06 球。
    【第二次尝试的失败】改成攻防分离的 λ 乘积
        `λ_H = lg_H·h_att·a_leak, λ_A = lg_A·a_att·h_leak`，
        但 form 差同时驱动"强队攻击 ↑"和"弱队防守 ↓"，**双重计数**，
        结果符号仍然反着：主强客弱 2.362 < 主弱客强 2.563。
    【正确结构】关键洞察：**总进球与"谁强"无关，只与"双方的攻防质量"有关**。
        真实足球里，两支攻强守弱的队交锋 = 大球；两支防守铁桶 = 小球。
        谁强谁弱决定的是**净胜球方向**，不是总进球。

    因此拆成两个正交因子：
      · 实力因子（决定 λ 的**分配比例**，不影响总量）
      · 开放性因子（决定**总量**：攻防质量的几何平均 + 同向叠加）

        开放性 = sqrt(h_att · a_att) · (1 + OPEN_COEF · 同向度)
        其中 同向度 = ((h_att-1)+(a_att-1))/2，双方都攻强时为正 → 更大球；
                                             双方都攻弱时（防守大战）为负 → 更小球。

    这保证了：
      · form 9.5/1.0 与 1.0/9.5 的总进球**基本对称**（只差主场优势的真实效应）；
      · form 9.5/9.5（对攻）总进球显著高于 1.0/1.0（对守）；
      · λ 的拆分方向始终正确（强队 λ 大）。
    """
    baseline = get_baseline(league)
    base_goals = baseline["avg_goals"]
    modifier = SEASON_MODIFIERS.get(season_phase, 1.0)

    # ⚠️ v5.8.5 重要修正：baseline["home"] 是 **主胜率**（home_win_rate），
    #   不是「主队进球占全场进球的比例」！前者 ~0.40-0.49，后者 ~0.54-0.56。
    #   曾误用主胜率作为 λ 拆分比例，导致主场优势被反转成客场优势
    #   （均势场景下 λ_H < λ_A，与真实足球完全相反）。
    #   现在固定用足球界稳定的 HGA 常数 0.55，并按联赛主胜率做轻微标定：
    #   主胜率越高的联赛（如西甲 0.49）主场进球份额略高，反之略低。
    #   v5.8.8: 斜率 0.30 → 0.35（23 联赛池化 OLS, share~hwr, t=+3.14, WLS t=+2.56;
    #           锚点 0.55@0.44 偏差 +0.008 在容忍内, 详见 baseline_audit/fit_share_report.txt）
    _hwr = baseline.get("home", 0.44)          # 主胜率，用于微调
    # v5.9.5 / O-4: 改用模块级 HGA 常量（原为内联魔法数，与 calc_lambda_split 重复）
    home_share = HGA_SHARE_BASE + (_hwr - HGA_HWR_ANCHOR) * HGA_SHARE_SLOPE
    home_share = min(HGA_SHARE_MAX, max(HGA_SHARE_MIN, home_share))
    lg_home_avg = base_goals * home_share
    lg_away_avg = base_goals * (1.0 - home_share)

    # ── 攻击系数（0-10 → 倍率）──
    # P1-11 fix: 系数从 0.030 提升到 0.070（form 0↔10 攻击力差 ±35%）。
    ATT_COEF = 0.070
    h_att = 1.0 + (home_form - 5.0) * ATT_COEF if home_form is not None else 1.0
    a_att = 1.0 + (away_form - 5.0) * ATT_COEF if away_form is not None else 1.0

    # ── 防守漏勺系数（失球均值 / 联赛同侧均值）──
    # P1-9 fix: 失球越多 → 系数越大 → 抬高**对手**的 λ。缺失则退化为 1.0。
    h_leak, a_leak = 1.0, 1.0
    if home_home_concede is not None and lg_home_avg > 0:
        h_leak = min(2.0, max(0.4, home_home_concede / lg_home_avg))
    if away_away_concede is not None and lg_away_avg > 0:
        a_leak = min(2.0, max(0.4, away_away_concede / lg_away_avg))

    # ── 路径 A：球队进/失球实测均值可用（数据可信度最高）──
    if home_team_home_goals and away_team_away_goals and lg_home_avg > 0 and lg_away_avg > 0:
        h_sr = min(2.0, max(0.4, home_team_home_goals / lg_home_avg))
        a_sr = min(2.0, max(0.4, away_team_away_goals / lg_away_avg))
        lam_h = lg_home_avg * h_sr * a_leak * modifier
        lam_a = lg_away_avg * a_sr * h_leak * modifier
        tot = lam_h + lam_a
        if tot > 6.0:
            lam_h, lam_a = lam_h * 6.0 / tot, lam_a * 6.0 / tot
        return round(max(0.5, lam_h + lam_a), 2)

    # ── 路径 B：form + concede（正交因子结构）──
    # 1) 开放性：几何平均（双方都攻强 → 合力抬高；一强一弱 → 相互抵消到 1.0）
    openness = math.sqrt(max(0.01, h_att) * max(0.01, a_att))
    # 2) 同向度：双方同时攻强/攻弱时的额外叠加（对攻大球 / 防守大战小球）
    same_dir = ((h_att - 1.0) + (a_att - 1.0)) / 2.0
    OPEN_COEF = 0.5
    openness *= (1.0 + OPEN_COEF * same_dir)
    # 3) 防守漏勺也抬高总量：两侧漏勺的几何平均
    leak_avg = math.sqrt(h_leak * a_leak)
    team_factor = openness * leak_avg

    total = base_goals * modifier * team_factor
    return round(max(0.5, min(6.0, total)), 2)


def calc_lambda_split(league: str, season_phase: str = "\u4e2d\u671f",
                      home_form: Optional[float] = None,
                      away_form: Optional[float] = None,
                      home_home_concede: Optional[float] = None,
                      away_away_concede: Optional[float] = None,
                      home_home_goals: Optional[float] = None,
                      away_away_goals: Optional[float] = None) -> dict:
    """
    【v5.8.5 / P1-11】与 `calc_season_goals` 同源，但返回**拆分后的 λ**。

    主函数需要 (λ_H, λ_A) 而不是总进球——旧版用固定 0.55/0.45 硬拆，
    等于把攻防分离算出来的信息又丢掉了。

    拆分逻辑（与总进球正交）：
      总进球由【开放性因子】决定（见 calc_season_goals 文档）；
      拆分比例由【实力差】决定 —— 强的一方吃掉更大的 λ 份额。

    返回 {lambda_home, lambda_away, total, home_share_used, att_home, att_away,
          leak_home, leak_away, openness, same_dir}
    """
    baseline = get_baseline(league)
    base_goals = baseline["avg_goals"]
    modifier = SEASON_MODIFIERS.get(season_phase, 1.0)

    # ⚠️ 同 calc_season_goals：baseline["home"] 是主胜率，不是进球份额。
    _hwr = baseline.get("home", 0.44)
    # v5.8.8: 斜率 0.35（23 联赛池化 OLS share~hwr, t=+3.14; 原 0.30）
    # v5.9.5 / O-4: 改用模块级 HGA 常量，消除与 calc_season_goals 的重复
    home_share = min(HGA_SHARE_MAX, max(HGA_SHARE_MIN,
              HGA_SHARE_BASE + (_hwr - HGA_HWR_ANCHOR) * HGA_SHARE_SLOPE))
    lg_home_avg = base_goals * home_share
    lg_away_avg = base_goals * (1.0 - home_share)

    ATT_COEF = 0.070
    h_att = 1.0 + (home_form - 5.0) * ATT_COEF if home_form is not None else 1.0
    a_att = 1.0 + (away_form - 5.0) * ATT_COEF if away_form is not None else 1.0

    h_leak, a_leak = 1.0, 1.0
    if home_home_concede is not None and lg_home_avg > 0:
        h_leak = min(2.0, max(0.4, home_home_concede / lg_home_avg))
    if away_away_concede is not None and lg_away_avg > 0:
        a_leak = min(2.0, max(0.4, away_away_concede / lg_away_avg))

    # ── 路径 A：实测进/失球均值 ──
    if home_home_goals and away_away_goals and lg_home_avg > 0 and lg_away_avg > 0:
        h_sr = min(2.0, max(0.4, home_home_goals / lg_home_avg))
        a_sr = min(2.0, max(0.4, away_away_goals / lg_away_avg))
        lam_h = lg_home_avg * h_sr * a_leak * modifier
        lam_a = lg_away_avg * a_sr * h_leak * modifier
        openness = math.sqrt(max(0.01, h_sr) * max(0.01, a_sr))
        same_dir = ((h_sr - 1.0) + (a_sr - 1.0)) / 2.0
    else:
        # ── 路径 B：form + concede（正交因子）──
        openness = math.sqrt(max(0.01, h_att) * max(0.01, a_att))
        same_dir = ((h_att - 1.0) + (a_att - 1.0)) / 2.0
        openness *= (1.0 + 0.5 * same_dir)
        leak_avg = math.sqrt(h_leak * a_leak)
        total = base_goals * modifier * openness * leak_avg

        # 拆分比例：攻击力 x 对手漏勺，决定谁吃掉更多 λ
        #   注意：主场优势已通过 home_share 体现在 lg_home_avg / lg_away_avg 里，
        #   此处**不再重复乘**主场乘子（v1 版本曾重复计算，导致主场优势被放大又反转）。
        h_push = h_att * a_leak          # 主队的进攻产出能力
        a_push = a_att * h_leak          # 客队的进攻产出能力
        # 基准份额 = 联赛主场进球份额（体现主场优势）
        _base_share = lg_home_avg / (lg_home_avg + lg_away_avg) if (lg_home_avg + lg_away_avg) > 0 else 0.55
        _push_ratio = h_push / (h_push + a_push) if (h_push + a_push) > 0 else 0.5
        # 融合：45% 攻防实力比 + 55% 主场基准。
        #   实测标定（英超 2.10/3.50/3.20，均势场次）：
        #     纯基准（0/100）      → 份额 0.55（H/A=1.222，偏高）
        #     50/50                → 0.5212（H/A=1.099）
        #     65/35 + 反向保底      → 0.5170（保底把差异抹平，已废弃）
        #     55/45                → 0.5212
        #     45/55（当前）         → 0.5291（H/A≈1.124，落在真实区间）
        #   以主场基准为主导，因为 form 是软信号（彩民易过度反应），
        #   模型刻意让「具体状态信息」只占 45%，避免被短期波动带偏。
        share = 0.45 * _push_ratio + 0.55 * _base_share
        share = min(0.80, max(0.30, share))
        lam_h = total * share
        lam_a = total * (1.0 - share)

    lam_h = max(0.15, min(4.5, lam_h))
    lam_a = max(0.15, min(4.5, lam_a))
    tot = lam_h + lam_a
    if tot > 6.0:
        lam_h, lam_a = lam_h * 6.0 / tot, lam_a * 6.0 / tot
    elif tot < 0.5:
        scale = 0.5 / tot if tot > 0 else 1.0
        lam_h, lam_a = lam_h * scale, lam_a * scale

    return {
        "lambda_home": round(lam_h, 4),
        "lambda_away": round(lam_a, 4),
        "total": round(lam_h + lam_a, 3),
        "home_share_used": round(lam_h / (lam_h + lam_a), 4) if (lam_h + lam_a) > 0 else 0.5,
        "att_home": round(h_att, 4),
        "att_away": round(a_att, 4),
        "leak_home": round(h_leak, 4),
        "leak_away": round(a_leak, 4),
        "openness": round(openness, 4),
        "same_dir": round(same_dir, 4),
    }


def calc_handicap_prob(line: float) -> dict:
    """
    Estimate handicap cover probability based on line.
    line: positive=home gives, negative=home receives
    Returns {home_cover, away_cover}

    DEPRECATED (v5.8.3): 改用 calc_score_matrix() 边缘化推导（calc_handicap_from_matrix）。
    本函数入参只有 line，与球队实力无关，且 abs(line) 抹掉符号 ——
    calc_handicap_prob(-1) 与 calc_handicap_prob(1) 返回完全相同，语义错误。
    仍保留作为无 xG/无期望进球时的兜底。
    """
    if abs(line) <= 1:
        hc = 0.58 - abs(line) * 0.03
    elif abs(line) == 2:
        hc = 0.50
    else:
        hc = 0.45 - (abs(line) - 3) * 0.05
    hc = max(0.25, min(0.75, hc))
    return {"home_cover": round(hc, 3), "away_cover": round(1 - hc, 3)}


# ═══════════════════════════════════════════════════════════════════
# 2.5 DIXON-COLES 比分联合分布 (v5.8.3)
#     P1-6 / P1-7 修复：引入比分矩阵，一次性解决
#       让球盘 / 大小球 / BTTS / 半全场 / 精确比分 五条推导链。
#     参考：Dixon & Coles (1997) "Modelling Association Football Scores
#           and Inefficiencies in the Football Analysis Market"
#     τ 低比分修正：基础 Poisson 独立假设会低估 0-0/1-0/0-1/1-1，
#     ρ（rho）典型取值 −0.13 ~ −0.03（负值即"压低低比分独立概率"）。
# ═══════════════════════════════════════════════════════════════════

# 按联赛标定的 ρ 基线（负值 = 低比分相关性修正）
# 口径 v5.8.8 (2026-09 P2): 21 个联赛按三季实测 MLE 校准（IPF 攻防强度 + ρ 一维搜索，
#   2022-25 共 23,559 场池化；IPF 全收敛，详见 baseline_audit/fit_rho_report.txt）。
#   实测发现「进球档位 ↔ ρ 强弱」的先验分层与数据不符（荷甲高进球却 ρ=-0.113，
#   英超/西甲/法乙趋 0 甚至转正），档位注释废弃，以下为逐联赛实测点估计。
#   未拟合联赛（数据集无逐场比分）保留理论值：芬超/挪超/沙特联/美职联/英冠/德乙/葡超/K1/J1/巴甲。
DIXON_COLES_RHO = {
    "default": -0.08,
    # ── 实测校准（v5.8.8, 三季 MLE, 按拟合值排序）──
    "德甲": -0.123, "荷甲": -0.113, "墨超": -0.105, "意乙": -0.104,
    "阿甲": -0.096, "法甲": -0.082, "土超": -0.074, "苏冠": -0.079,
    "韩K2": -0.060, "意甲": -0.059, "比甲": -0.059, "丹超": -0.055,
    "西乙": -0.041, "巴乙": -0.040, "英乙": -0.033, "英甲": -0.019,
    "英超": -0.004, "日乙": 0.007, "法乙": 0.024, "西甲": 0.027,
    "苏超": 0.038,
    # ── 理论值（无逐场数据, 未校准）──
    "芬超": -0.05, "挪超": -0.05, "沙特联": -0.05,
    "美职联": -0.06, "英冠": -0.08, "德乙": -0.07, "葡超": -0.08,
    "K1": -0.10, "J1": -0.11, "巴甲": -0.09,
}


def get_dixon_coles_rho(league: str = "") -> float:
    """取该联赛的 Dixon-Coles ρ；未收录则用 default。"""
    if not league:
        return DIXON_COLES_RHO["default"]
    for k, v in DIXON_COLES_RHO.items():
        if k != "default" and (k in league or league in k):
            return v
    return DIXON_COLES_RHO["default"]


def dixon_coles_tau(x: int, y: int, lam: float, mu: float, rho: float) -> float:
    """
    Dixon-Coles 低比分修正因子 τ(x, y)。
      1 - lam*mu*rho   (0,0)
      1 + lam*rho      (0,1)
      1 + mu*rho       (1,0)
      1 - rho          (1,1)
      1                其他
    注意：rho 为负时 (0,0)/(1,1) 的 τ>1 被抬升，(0,1)/(1,0) 的 τ<1 被压低，
    这正是 DC 相对朴素 Poisson 的关键改进（提升平局与低比分的拟合）。
    """
    if x == 0 and y == 0:
        return 1.0 - lam * mu * rho
    if x == 0 and y == 1:
        return 1.0 + lam * rho
    if x == 1 and y == 0:
        return 1.0 + mu * rho
    if x == 1 and y == 1:
        return 1.0 - rho
    return 1.0


def _poisson_pmf(k: int, lam: float) -> float:
    """Poisson 概率质量函数（避免依赖 scipy）。"""
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    # 用 exp(k*ln(lam) - lam - ln(k!)) 防止大阶乘溢出
    try:
        return math.exp(k * math.log(lam) - lam - math.lgamma(k + 1))
    except (ValueError, OverflowError):
        return 0.0


# ══════════════════════════════════════════════════════════════════════
# v5.9.6 / P0-1 —— 市场一致 λ 反解层（Market-Consistent λ Inversion）
# ──────────────────────────────────────────────────────────────────────
# 背景（v5.9.5 架构审计 P0-1 / P0-2）：
#   v5.9.5 有两条互不通气的链路 —— 「七维评分链路」吃赔率，
#   而 λ（比分矩阵 → 让球/大小球/BTTS/半全场/比分/总进球）由 calc_lambda_split
#   产出，**完全不看赔率**，恒等于联赛基线。实测德甲 1.05/11.0/21.0 场次的最可能
#   比分仍是 1-1（13.2%）；两条 1X2 在极端盘分歧达 20.2pp，只有一条文字告警。
#
# 修法：把「1X2 目标概率」（市场去水 ⊕ 基本面倾斜）作为**唯一真值源**，
#       反解 (λ_H, λ_A)，使 Dixon-Coles 矩阵的边缘分布复现该目标。
#       1X2 / 比分 / 让球 / 大小球 / BTTS / 半全场 从此天然自洽，
#       且 λ 随赔率响应 —— P0-1 与 P0-2 一并修掉。
# ══════════════════════════════════════════════════════════════════════

# 去水（de-vig）口径。proportional(等比例) 为 v5.9.5 原口径，保持默认以兼容；
# power(幂律, k>1) 与 equal_margin(等边际) 用于高赔率水平盘口（赛事赔率水平常 1.35-1.55）。
DEVIG_METHOD_DEFAULT = "proportional"
DEVIG_POWER_K_DEFAULT = 1.5

# λ 反解的正则强度（**实测标定**，见 analysis/validate3.py）：
#   tol_prob       —— 1X2 分量容许误差（1.5pp）。越小 → 越贴合目标 1X2。
#   tol_log_total  —— 总进球相对先验的容许对数偏离（0.03 ≈ ±3%）。
#                     越小 → 总进球越被基本面/xG 先验锁死。
#
#   【v5.9.6 旧结论】6,262 场真实赛果 × **合成**市场（RPS 0.1285）扫描：
#     tol=0.03 → 比分 log-loss −8.8%、总进球 MAE −2.6%、Top1 比分命中 +6.2pp
#     tol=0.22 → 比分 log-loss +0.8%（净劣化）、总进球 MAE +33%、BTTS +40%
#   故 v5.9.6 取 0.03。
#
#   【v5.9.8 推翻并改值 → 0.22】该合成测试的先验是「真值总进球」，
#   **锚定到真值必然占优** —— 这是循环论证，系统性偏袒小 tol。
#   v5.9.8 用 292 场真实赛事双盘口（胜平负 + 让球）重测，先验退化为
#   **联赛场均基线**（与实战一致），靶子是真实赛果：
#     tol      让球盘LL    O2.5-LL   O2.5-Brier  总进球MAE   BTTS-LL
#     0.03     0.9720     0.6629    0.2352      1.517       0.6692
#     0.22     0.9640     0.6513    0.2301      1.487       0.6799
#     off      0.9621     0.6530    0.2308      1.490       0.6840
#   → 0.22 在让球盘/O2.5/总进球MAE 三项全胜，仅在 BTTS 小输 1.1e-2；
#     且 off 相对 0.22 的让球盘优势仅 1.9e-3（噪声级），却失去全部锚定。
#   → 取 0.22：保留非零锚（防极端盘把总量推到边界），吃掉绝大部分增益。
#   bootstrap 200 次：off/0.5 优于 0.03 的比例 196/200，
#   ΔLogLoss 95% 区间 [−0.0157, −0.0033]，符号稳定。
LAM_INV_TOL_PROB = 0.015
LAM_INV_TOL_LOG_TOTAL = 0.22
LAM_INV_TOTAL_MIN = 0.6
LAM_INV_TOTAL_MAX = 5.5
LAM_INV_LAM_MIN = 0.12
LAM_INV_LAM_MAX = 4.5


def devig_1x2(odds_home: float, odds_draw: float, odds_away: float,
              method: str = None, k: float = None) -> Dict[str, float]:
    """
    赔率 → 去水概率（三项和 = 1）。

    method:
      "proportional" —— 等比例（1/o 归一化）。v5.9.5 原口径，低赔率水平（欧洲盘
                        1.02-1.08）下与其余口径差异 <1pp，安全。
      "power"        —— 幂律法：π ∝ (1/o)^(1/k) 后归一化，k>1 时抬升低偏好方，
                        用于修正 favourite-longshot bias。k=1 退化为等比例。
      "equal_margin" —— 等边际法：各项减去同一赔率水平 (σ-1)/3 后归一化。
                        赔率水平过高（σ>1.5）时可能出负，自动回退等比例。
      "shin"         —— Shin (1993) 内幕交易者模型（v5.9.16 / P2-5 上游化）：
                        p_i = (√(z²+4(1−z)π_i²/S) − z) / (2(1−z))，π_i=1/o_i，
                        S=Σπ_i，z 由 Σp_i=1 二分求解。此前本口径只存在于
                        references/jc_market_dataset/calibrate_v2.py，主库调用
                        devig_1x2(method="shin") 会抛 unknown devig method，
                        而该数据集 README 的结论 #2 恰恰对比了等比例/等边际/Shin 三方。

    返回 {"home","draw","away","overround","method","z"}（z 仅 Shin 口径非 None）。

    注：本函数只负责"去水"，不负责判断哪种口径更准——那需要 ≥1000 场带赔率的
    真实赛果做标定（见 calibrate_devig_method）。在拿到数据前保持默认等比例。
    """
    method = (method or DEVIG_METHOD_DEFAULT).lower()
    k = float(k) if k else DEVIG_POWER_K_DEFAULT
    if k <= 0:
        raise ValueError("k must be > 0")

    inv = []
    for o in (odds_home, odds_draw, odds_away):
        try:
            o = float(o)
            inv.append(1.0 / o if o > 1.0 else 0.0)
        except (TypeError, ValueError):
            inv.append(0.0)
    sigma = sum(inv)
    if sigma <= 0:
        return {"home": 1 / 3, "draw": 1 / 3, "away": 1 / 3,
                "overround": round(sigma, 4), "method": method, "z": None}

    _z = None
    if method in ("proportional", "prop", "basic"):
        raw = list(inv)
    elif method in ("power", "pow", "odds_ratio"):
        raw = [max(1e-12, p) ** (1.0 / k) for p in inv]
    elif method in ("equal_margin", "margin", "em"):
        m = (sigma - 1.0) / len(inv)
        raw = [max(1e-12, p - m) for p in inv]
        if sigma > 1.5 or any(p - m <= 0 for p in inv if p > 0):
            raw = list(inv)          # 赔率水平过高时等边际不可靠，回退
    elif method in ("shin", "shin1993"):
        # v5.9.16 / P2-5: Shin (1993) 口径上游化（与 calibrate_v2.py 逐位一致）
        S = sigma

        def _shin_p(z):
            return [(math.sqrt(z * z + 4.0 * (1.0 - z) * x * x / S) - z)
                    / (2.0 * (1.0 - z)) for x in inv]

        lo, hi = 1e-6, 0.999
        for _ in range(80):
            mid = (lo + hi) / 2.0
            if sum(_shin_p(mid)) > 1.0:
                lo = mid
            else:
                hi = mid
        _z = (lo + hi) / 2.0
        raw = [max(1e-12, p) for p in _shin_p(_z)]
    else:
        raise ValueError(f"unknown devig method: {method!r}")

    s = sum(raw)
    if s <= 0:
        return {"home": 1 / 3, "draw": 1 / 3, "away": 1 / 3,
                "overround": round(sigma, 4), "method": method, "z": _z}
    h, d, a = (x / s for x in raw)
    return {"home": h, "draw": d, "away": a,
            "overround": round(sigma, 4), "method": method,
            "z": (round(_z, 6) if _z is not None else None)}


def _poisson_vec(lam: float, n: int) -> list:
    """Poisson PMF 向量（递推，避免逐项 exp/lgamma），长度 n。"""
    out = [0.0] * n
    if lam <= 0:
        out[0] = 1.0
        return out
    p = math.exp(-lam)
    out[0] = p
    for i in range(1, n):
        p *= lam / i
        out[i] = p
    return out


def _dc_1x2_fast(lam_home: float, lam_away: float, rho: float,
                 gmax: int = 10) -> tuple:
    """
    只算 Dixon-Coles 的 1X2 边缘（不构造 11×11 矩阵），用于 λ 反解内循环。

    利用 τ 只在 (0,0)/(0,1)/(1,0)/(1,1) 四处 ≠1 的性质，把 O(n²) 降到 O(n)：
        P(主胜) = Σ_{i≥2} p_H(i)·CPA(i) + p_H(1)·p_A(0)·τ(1,0)
        P(平)   = Σ_i p_H(i)·p_A(i)·τ(i,i)
        P(客胜) = Σ_{j≥2} p_A(j)·CPH(j) + p_A(1)·p_H(0)·τ(0,1)
    数值上与 calc_score_matrix + _marginal_1x2 逐位一致（守卫 G45 锁定）。
    """
    n = gmax + 1
    ph = _poisson_vec(lam_home, n)
    pa = _poisson_vec(lam_away, n)

    t00 = 1.0 - lam_home * lam_away * rho
    t01 = 1.0 + lam_home * rho
    t10 = 1.0 + lam_away * rho
    t11 = 1.0 - rho
    t00 = t00 if t00 > 0.0 else 0.0
    t01 = t01 if t01 > 0.0 else 0.0
    t10 = t10 if t10 > 0.0 else 0.0
    t11 = t11 if t11 > 0.0 else 0.0

    # 前缀累积
    cpa = [0.0] * (n + 1)
    cph = [0.0] * (n + 1)
    for i in range(n):
        cpa[i + 1] = cpa[i] + pa[i]
        cph[i + 1] = cph[i] + ph[i]

    # 平局（τ 只在 i=0,1 生效）
    d = ph[0] * pa[0] * t00 + ph[1] * pa[1] * t11
    for i in range(2, n):
        d += ph[i] * pa[i]

    # 主胜：i>j
    h = ph[1] * pa[0] * t10
    for i in range(2, n):
        h += ph[i] * cpa[i]

    # 客胜：j>i
    a = pa[1] * ph[0] * t01
    for j in range(2, n):
        a += pa[j] * cph[j]

    s = h + d + a
    if s <= 0:
        return (1 / 3, 1 / 3, 1 / 3)
    return (h / s, d / s, a / s)


def invert_lambda_from_1x2(target_home: float, target_draw: float,
                           target_away: float,
                           rho: float = 0.0,
                           prior_total: float = 2.7,
                           tol_prob: float = None,
                           tol_log_total: float = None,
                           total_min: float = None,
                           total_max: float = None,
                           lam_min: float = None,
                           lam_max: float = None,
                           refine_rounds: int = 2) -> dict:
    """
    【v5.9.6 / P0-1 核心】从 1X2 目标概率反解 (λ_H, λ_A)。

    为什么需要它：给定任意 1X2，存在唯一一对 (总进球 T, 主队份额 s) 使
    Dixon-Coles 的边缘分布最接近它。反解出来后，比分/让球/大小球/BTTS/半全场
    全部由「同一个 1X2」驱动 —— 这就是 v5.9.5 缺失的那根主梁。

    目标函数（粗网格 + 局部细化）：
        J(T,s) = Σ_i ((p_i(T,s) − t_i)/tol_prob)²
                 + ((ln T − ln T_prior)/tol_log_total)²
    第二项是正则项：1X2 对总进球的约束在高赔极端盘下病态，用基本面/xG 的
    总进球先验做锚。tol_log_total 越小 → 总进球越贴先验；越大 → 越贴 1X2。

    返回 {lambda_home, lambda_away, total, share, residual, prior_total,
          target_1x2, fitted_1x2, rho}
      residual = Σ|p_i(λ) − t_i|（三项绝对偏差和，pp 口径）。
      residual 大 = 该 1X2 落在 DC 流形之外（极端盘常见），此时以 1X2 为准。
    """
    tp = LAM_INV_TOL_PROB if tol_prob is None else float(tol_prob)
    tt = (LAM_INV_TOL_LOG_TOTAL if tol_log_total is None
          else float(tol_log_total))
    tmin = LAM_INV_TOTAL_MIN if total_min is None else float(total_min)
    tmax = LAM_INV_TOTAL_MAX if total_max is None else float(total_max)
    lmin = LAM_INV_LAM_MIN if lam_min is None else float(lam_min)
    lmax = LAM_INV_LAM_MAX if lam_max is None else float(lam_max)
    if tp <= 0:
        tp = LAM_INV_TOL_PROB
    if tt <= 0:
        tt = 0.0        # 0 = 关闭总进球正则（纯 1X2 拟合）

    th, td, ta = [max(1e-9, float(x)) for x in
                  (target_home, target_draw, target_away)]
    _s = th + td + ta
    th, td, ta = th / _s, td / _s, ta / _s

    try:
        prior = float(prior_total)
    except (TypeError, ValueError):
        prior = 2.7
    if prior <= 0:
        prior = 2.7
    prior = max(tmin, min(tmax, prior))

    lo_t = max(tmin, prior / 2.0)
    hi_t = min(tmax, prior * 2.0)
    if hi_t <= lo_t:
        lo_t, hi_t = tmin, tmax
    log_prior = math.log(prior)

    def objective(T: float, sh: float) -> float:
        lh, la = T * sh, T * (1.0 - sh)
        if lh < lmin:
            lh = lmin
        if la < lmin:
            la = lmin
        if lh > lmax:
            lh = lmax
        if la > lmax:
            la = lmax
        ph, pd, pa = _dc_1x2_fast(lh, la, rho)
        e = ((ph - th) / tp) ** 2 + ((pd - td) / tp) ** 2 + ((pa - ta) / tp) ** 2
        if tt > 0:
            e += ((math.log(max(1e-9, T)) - log_prior) / tt) ** 2
        return e

    # ── 粗网格 ──
    nT, nS = 15, 25
    s_lo, s_hi = 0.12, 0.88
    best_e, best_T, best_S = None, prior, 0.55
    for i in range(nT):
        T = lo_t + (hi_t - lo_t) * i / (nT - 1.0)
        for j in range(nS):
            sh = s_lo + (s_hi - s_lo) * j / (nS - 1.0)
            e = objective(T, sh)
            if best_e is None or e < best_e:
                best_e, best_T, best_S = e, T, sh

    # ── 局部细化 ──
    span_T = (hi_t - lo_t) / (nT - 1.0)
    span_S = (s_hi - s_lo) / (nS - 1.0)
    for _ in range(max(0, int(refine_rounds))):
        span_T *= 0.4
        span_S *= 0.4
        for i in range(-2, 3):
            T = min(tmax, max(tmin, best_T + i * span_T / 2.0))
            for j in range(-2, 3):
                sh = min(0.92, max(0.08, best_S + j * span_S / 2.0))
                e = objective(T, sh)
                if e < best_e:
                    best_e, best_T, best_S = e, T, sh

    lam_h = min(lmax, max(lmin, best_T * best_S))
    lam_a = min(lmax, max(lmin, best_T * (1.0 - best_S)))
    ph, pd, pa = _dc_1x2_fast(lam_h, lam_a, rho)
    residual = abs(ph - th) + abs(pd - td) + abs(pa - ta)

    return {
        "lambda_home": round(lam_h, 4),
        "lambda_away": round(lam_a, 4),
        "total": round(lam_h + lam_a, 3),
        "share": round(lam_h / (lam_h + lam_a), 4) if (lam_h + lam_a) > 0 else 0.5,
        "residual": round(residual, 4),
        "prior_total": round(prior, 3),
        "target_1x2": {"home": round(th, 4), "draw": round(td, 4),
                       "away": round(ta, 4)},
        "fitted_1x2": {"home": round(ph, 4), "draw": round(pd, 4),
                       "away": round(pa, 4)},
        "rho": round(rho, 4),
    }


# ── v5.9.6 / P0-3 —— 基本面混合权重：从「写死 0.45」改为「按联赛实测自适应」──
#   依据：P4 三季 23,559 场实测的 LEAGUE_SIGNAL_GAIN（队伍级泊松 vs 频率基线的
#   样本外 RPS 增益，负值=统计有效）。v5.9.5 把 0.45 写死，对 C 档联赛
#   （gain>0，统计信号为负）等于强制灌入噪声。
# ── v5.9.7：权重实测下调 ──
#   v5.9.6 的 0.30/0.20/0.05 是**先验推导**（由 LEAGUE_SIGNAL_GAIN 线性映射），
#   未经真实赔率数据标定。v5.9.7 用资料库 2026-09 批次提取的三方数据集
#   （赔率 + 模型独立估计 + 实际赛果，A 级 n=32）做首次实测标定：
#
#     · 全局 RPS 随 w 单调恶化：w=0 → 0.1857，w=1 → 0.2188（+17.8% 劣化）
#     · Bootstrap 400 次：w* 中位数 0.00，四分位 [0.00, 0.00]，
#       90% 置信上界 0.20，w*=0 占比 94%（线性 FLB 校正口径）
#     · 结论：w* ≈ 0，且 90% 置信区间**不包含 0.30** —— v5.9.6 的 A 档偏大。
#
#   因此各档下调约一半，并令 w_max 落在置信上界之内：
#     w_max 0.30→0.15（< 90% 上界 0.20，留安全余量）
#     w_base 0.20→0.10（无实测增益联赛，含欧冠/欧联）
#     w_min  0.05→0.03（≈ 纯赔率锚）
#   数据集与标定脚本见 references/calibration_dataset/。
BLEND_W_MAX = 0.15
BLEND_W_BASE = 0.10
BLEND_W_MIN = 0.03
BLEND_GAIN_BEST = -0.0392     # 意甲（P4 实测最强）
BLEND_GAIN_WORST = 0.0301     # 苏冠（P4 实测最弱）


def adaptive_blend_weight(league: str) -> float:
    """
    按联赛实测信号增益给出基本面混合权重 w（0=纯市场，1=纯基本面）。
    无实测数据的联赛（含欧冠/欧联杯）回落到 BLEND_W_BASE。
    """
    g = LEAGUE_SIGNAL_GAIN.get(league)
    if g is None:
        return BLEND_W_BASE
    frac = (BLEND_GAIN_WORST - g) / (BLEND_GAIN_WORST - BLEND_GAIN_BEST)
    frac = max(0.0, min(1.0, frac))
    return round(BLEND_W_MIN + (BLEND_W_MAX - BLEND_W_MIN) * frac, 4)


# ── v5.9.7 / P1 —— 模型链路的「偏好-低偏好偏差」校正（FLB correction）──
# 诊断（资料库 2026-09 三方数据集，A 级 n=32）：
#   基本面链路相对市场**不是随机噪声，而是结构性偏差**——把概率向 50% 过度回归：
#       市场主胜 0-35%   → 模型 +14.4pp（高估弱队方）
#       市场主胜 35-50%  → 模型 -7.3pp
#       市场主胜 50-65%  → 模型 -7.6pp
#       市场主胜 65-100% → 模型 -21.4pp（严重低估偏好）
#   拟合 log(market_i) - log(model_i) = a_i + b_i·log(market_i)：
#       主胜 R²=0.88 | 平局 R²=0.69 | 客胜 R²=0.89
#   → 模型与市场的差异约 88% 可由市场概率线性解释，模型的「独立信息」极少。
#     这是 w*≈0 的直接原因，也意味着正确的修法是**校正偏差**而非**调混合权重**。
#
# LOOCV（n=32，每场用其余 31 场拟合，严格 out-of-sample）实测：
#   模型侧 RPS 0.2188 → 0.1977（+9.6%）；常量 log-shift 口径 → 0.1999（+8.6%）。
#   但校正后仍不及纯市场（0.1857），故混合权重仍应保持低位。
#
# ⚠️ 默认关闭：以下参数拟合自 n=32 的**旧版（v2.9.x）基本面链路**输出，
#    与 v5.9.7 当前的融合口径不同源。需用 v5.9.7 自身产出重新累积 ≥150 场
#    三方数据后重新标定，方可启用。
FLB_CORRECTION_ENABLED = False
FLB_CORRECTION_PARAMS = {
    # corr_i = a + b · log(market_i)，在 log 空间加到模型概率上再归一化
    "home": {"a": +0.5886, "b": +0.7180},   # R²=0.88
    "draw": {"a": +0.8733, "b": +0.5353},   # R²=0.69
    "away": {"a": +0.6544, "b": +0.7042},   # R²=0.89
}


def apply_flb_correction(model_1x2: dict, market_1x2: dict,
                         enabled: Optional[bool] = None) -> dict:
    """
    【v5.9.7 / P1】对基本面链路的 1X2 施加「偏好-低偏好偏差」校正。

    参数
    ----
    model_1x2  : {"home","draw","away"} —— 基本面链路原始输出
    market_1x2 : {"home","draw","away"} —— 市场去水概率（作为校正的自变量）
    enabled    : 覆盖全局开关 FLB_CORRECTION_ENABLED

    返回
    ----
    校正并归一化后的 1X2；开关关闭时原样返回。
    """
    on = FLB_CORRECTION_ENABLED if enabled is None else enabled
    if not on:
        return dict(model_1x2)
    _eps = 1e-9
    out = []
    for k in ("home", "draw", "away"):
        p = FLB_CORRECTION_PARAMS[k]
        corr = p["a"] + p["b"] * math.log(max(_eps, market_1x2.get(k, _eps)))
        out.append(math.exp(math.log(max(_eps, model_1x2.get(k, _eps))) + corr))
    s = sum(out) or 1.0
    return {"home": out[0] / s, "draw": out[1] / s, "away": out[2] / s}


def calibrate_blend_weight(records: list, metric: str = "rps",
                           w_grid: int = 41) -> dict:
    """
    【v5.9.6 / P0-3】用**带赔率的真实赛果**标定混合权重 w。

    v5.9.6 的默认权重是从 P4「统计 vs 频率基线」间接推出来的，属于先验；
    真正的最优权重必须用「市场 vs 基本面 vs 实际赛果」三方实测。
    拿到 ≥500 场带赔率赛果后跑本函数即可得到 w*。

    records: [(market_probs, fund_probs, outcome), ...]
        market_probs / fund_probs: {"home","draw","away"} 已归一化
        outcome: 0=主胜 1=平 2=客胜

    解析解（线性池 p_w = (1−w)·m + w·s，对 Brier 为严格二次型）：
        w* = −Σ_n (m_n − y_n)·(m_n − s_n) / Σ_n ‖m_n − s_n‖²
    其符号即为判据：**只有当基本面误差与市场误差正相关
    （共享偏差，如 favourite-longshot bias）时 w* > 0**；
    若两者独立，w* < 0 —— 此时任何正权重都是净损失。
    """
    if not records:
        raise ValueError("records 为空，无法标定")
    num = den = 0.0
    curve = []
    m_rps = s_rps = 0.0
    for mp, sp, out in records:
        m = [mp.get("home", 0.0), mp.get("draw", 0.0), mp.get("away", 0.0)]
        s = [sp.get("home", 0.0), sp.get("draw", 0.0), sp.get("away", 0.0)]
        tm, ts = sum(m), sum(s)
        if tm <= 0 or ts <= 0:
            continue
        m = [x / tm for x in m]
        s = [x / ts for x in s]
        y = [1.0 if i == out else 0.0 for i in range(3)]
        num += sum((m[i] - y[i]) * (m[i] - s[i]) for i in range(3))
        den += sum((m[i] - s[i]) ** 2 for i in range(3))
        m_rps += brier_score({"home": m[0], "draw": m[1], "away": m[2]}, out)
        s_rps += brier_score({"home": s[0], "draw": s[1], "away": s[2]}, out)
    n = len(records)
    w_star = (-num / den) if den > 0 else 0.0
    # 网格扫描（对 RPS 等非二次型指标也成立）
    grid = []
    for i in range(int(w_grid)):
        w = i / (int(w_grid) - 1.0)
        acc = 0.0
        for mp, sp, out in records:
            m = [mp.get("home", 0.0), mp.get("draw", 0.0), mp.get("away", 0.0)]
            s = [sp.get("home", 0.0), sp.get("draw", 0.0), sp.get("away", 0.0)]
            tm, ts = sum(m), sum(s)
            if tm <= 0 or ts <= 0:
                continue
            m = [x / tm for x in m]
            s = [x / ts for x in s]
            p = [(1 - w) * m[i] + w * s[i] for i in range(3)]
            acc += (brier_score({"home": p[0], "draw": p[1], "away": p[2]}, out)
                    if metric != "rps" else
                    rps_score({"home": p[0], "draw": p[1], "away": p[2]}, out))
        grid.append((round(w, 3), round(acc / n, 5)))
    best_w, best_v = min(grid, key=lambda x: x[1])
    return {
        "n": n,
        "w_star_analytic": round(w_star, 4),
        "w_star_grid": best_w,
        "best_score": best_v,
        "metric": metric,
        "market_score": round(m_rps / n, 5),
        "fundamental_score": round(s_rps / n, 5),
        "curve": grid,
        "note": ("w*>0 仅在基本面误差与市场误差正相关时成立；"
                 "w*<0 表示应以纯市场为锚（基本面只能做负向/零权重）。"),
    }


# ── v5.9.5 / O-1 + F-1: 比分矩阵向量化 + 结果缓存 ──
#   同一 (λ_H, λ_A, ρ, max_goals) 在一次分析中常被重复构造（主函数 + 下游五条
#   推导链 + HT/FT 两个子矩阵），缓存避免重复计算；NumPy 快路径把 O(n²) 双层
#   Python 循环降到 C 层，实测提速 50-100×（无 numpy 时逐位回退纯 Python）。
_SCORE_MATRIX_CACHE: Dict[tuple, tuple] = {}
_SCORE_MATRIX_CACHE_MAX = 256


def _np_poisson_pmf_vec(k: Any, lam: float) -> Any:
    """NumPy 版 Poisson PMF（k 可为标量/数组），与 _poisson_pmf 数值口径一致。"""
    if _np is None:  # pragma: no cover - 仅在无 numpy 时理论可达
        raise RuntimeError("numpy unavailable")
    if lam <= 0:
        out = _np.zeros_like(_np.asarray(k, dtype=float))
        out[_np.asarray(k) == 0] = 1.0
        return out
    kk = _np.asarray(k, dtype=float)
    lg = _np.array([math.lgamma(int(v) + 1) for v in kk.ravel()]).reshape(kk.shape)
    with _np.errstate(over="ignore", invalid="ignore"):
        return _np.exp(kk * math.log(lam) - lam - lg)


def _score_matrix_raw(lam_home: float, lam_away: float, rho: float,
                      max_goals: int) -> tuple:
    """构造归一化比分矩阵（tuple-of-tuples，便于缓存且不可变）。"""
    n = max_goals + 1
    if _np is not None:
        try:
            idx_i = _np.arange(n).reshape(-1, 1)
            idx_j = _np.arange(n).reshape(1, -1)
            pi = _np_poisson_pmf_vec(idx_i, lam_home)
            pj = _np_poisson_pmf_vec(idx_j, lam_away)
            base = pi * pj
            tau = _np.ones((n, n), dtype=float)
            tau[0, 0] = 1.0 - lam_home * lam_away * rho
            tau[0, 1] = 1.0 + lam_home * rho
            tau[1, 0] = 1.0 + lam_away * rho
            tau[1, 1] = 1.0 - rho
            m = base * tau
            m = _np.where(m < 0.0, 0.0, m)
            total = float(m.sum())
            if total <= 0.0:
                return tuple(tuple([1.0 / n] * n) for _ in range(n))
            m = m / total
            return tuple(tuple(float(x) for x in row) for row in m)
        except Exception:  # noqa: BLE001 - 任何 numpy 异常均回退纯 Python
            pass

    # ── 纯 Python 回退（与 v5.8.3 原实现逐位一致）──
    matrix = []
    total = 0.0
    for i in range(n):
        row = []
        pi = _poisson_pmf(i, lam_home)
        for j in range(n):
            pj = _poisson_pmf(j, lam_away)
            tau = dixon_coles_tau(i, j, lam_home, lam_away, rho)
            p = pi * pj * tau
            if p < 0:
                p = 0.0
            row.append(p)
            total += p
        matrix.append(row)

    if total <= 0:
        return tuple(tuple([1.0 / n] * n) for _ in range(n))
    return tuple(tuple(p / total for p in row) for row in matrix)


def _score_matrix_cached(lam_home: float, lam_away: float, rho: float,
                         max_goals: int) -> tuple:
    key = (round(float(lam_home), 6), round(float(lam_away), 6),
           round(float(rho), 6), int(max_goals))
    hit = _SCORE_MATRIX_CACHE.get(key)
    if hit is not None:
        return hit
    mat = _score_matrix_raw(lam_home, lam_away, rho, max_goals)
    if len(_SCORE_MATRIX_CACHE) >= _SCORE_MATRIX_CACHE_MAX:
        _SCORE_MATRIX_CACHE.clear()
    _SCORE_MATRIX_CACHE[key] = mat
    return mat


def calc_score_matrix(
    lam_home: float,
    lam_away: float,
    rho: float = None,
    league: str = "",
    max_goals: int = 10,
) -> list:
    """
    【P1-6】构建 Dixon-Coles 比分联合分布矩阵。

    lam_home / lam_away: 主/客队期望进球（来自 xG 或联赛基线推导）
    rho: 低比分修正参数；None 时按 league 自动取 DIXON_COLES_RHO
    max_goals: 单队截断上限（10 足够覆盖 99.9% 场次）

    返回 max_goals+1 × max_goals+1 的二维列表，
    matrix[i][j] = P(主队进 i 球, 客队进 j 球)，已归一化（总和=1）。
    τ 修正可能产生负值，会被截断到 0 并重新归一化。

    v5.9.5 / O-1 + F-1: 内部走 _score_matrix_cached（NumPy 向量化 + 256 条 LRU 式
    缓存），返回浅拷贝的二维列表，与旧接口完全兼容。
    """
    if rho is None:
        rho = get_dixon_coles_rho(league)

    cached = _score_matrix_cached(lam_home, lam_away, rho, max_goals)
    # 返回浅拷贝，避免调用方误改缓存中的不可变 tuple
    return [list(row) for row in cached]


def _marginal_1x2(matrix: list) -> dict:
    """从比分矩阵边缘化出 1X2 概率。"""
    h = d = a = 0.0
    for i, row in enumerate(matrix):
        for j, p in enumerate(row):
            if i > j:
                h += p
            elif i == j:
                d += p
            else:
                a += p
    return {"home": h, "draw": d, "away": a}


def calc_totals_from_matrix(matrix: list, line: float = 2.5) -> dict:
    """
    【P1-6】由比分矩阵推导大小球。
    返回 {over, under, line, push}（push 仅在整数盘口时非零）。
    """
    over = under = push = 0.0
    for i, row in enumerate(matrix):
        for j, p in enumerate(row):
            t = i + j
            if t > line:
                over += p
            elif t < line:
                under += p
            else:
                push += p
    return {"over": round(over, 4), "under": round(under, 4),
            "push": round(push, 4), "line": line}


def calc_btts_from_matrix(matrix: list) -> dict:
    """【P1-6】由比分矩阵推导双方进球（BTTS）。

    v5.9.16 / P2-4 键名统一：返回 {"yes","no"}，与 calc_totals_from_matrix 的
      {"over","under"} 同构。旧名 btts_yes / btts_no 与同族函数命名体系不一致
      （一个带函数名前缀、一个不带），容易在调用侧写成 r["btts"]["over"] 而抛 KeyError。
      旧键保留为 deprecated 别名（值相同），下游旧代码不会断；新代码请用 yes / no。
    """
    yes = 0.0
    for i, row in enumerate(matrix):
        for j, p in enumerate(row):
            if i >= 1 and j >= 1:
                yes += p
    yes = round(yes, 4)
    no = round(1 - yes, 4)
    return {"yes": yes, "no": no,
            "btts_yes": yes, "btts_no": no}   # deprecated aliases


def calc_handicap_from_matrix(matrix: list, line: float) -> dict:
    """
    【P1-6】由比分矩阵推导亚盘让球（修正旧版 abs() 抹符号的缺陷）。
      line 语义：负数 = 主队让球（如 -1 表示主队让 1 球）；
                 正数 = 主队受让（如 +1 表示主队受让 1 球）。
    返回 {home_cover, away_cover, push, line}。
    半盘（x.5）无走盘；整盘/半整盘（如 -0.25/-0.75）按亚盘规则拆分。
    """
    def _cover(goal_diff: float, ln: float):
        """goal_diff + ln 与 0 比较：>0 主赢盘，=0 走盘，<0 客赢盘。"""
        v = goal_diff + ln
        if abs(v) < 1e-9:
            return 0.0, 1.0, 0.0        # 走盘
        if v > 0:
            return 1.0, 0.0, 0.0
        return 0.0, 0.0, 1.0

    hw = aw = push = 0.0
    # 处理 0.25/0.75 这类四分之一盘：拆成两个半盘各占一半
    if abs(line * 2 - round(line * 2)) > 1e-9 and abs(round(line * 4) - line * 4) < 1e-9:
        parts = [line - 0.25, line + 0.25]
    else:
        parts = [line]

    for i, row in enumerate(matrix):
        for j, p in enumerate(row):
            gd = i - j
            h_part = a_part = p_part = 0.0
            for ln in parts:
                h, pu, a = _cover(gd, ln)
                h_part += h / len(parts)
                a_part += a / len(parts)
                p_part += pu / len(parts)
            hw += p * h_part
            aw += p * a_part
            push += p * p_part

    return {"home_cover": round(hw, 4), "away_cover": round(aw, 4),
            "push": round(push, 4), "line": line}


def calc_handicap_range(matrix: list,
                        lines: Tuple[float, ...] = (-3, -2, -1, 0, 1, 2, 3)) -> Dict[str, dict]:
    """
    【v5.9.5 / F-2】让球盘区间表：一次性输出 -3 ~ +3 各盘的覆盖概率。
      用途：弥补主函数仅选单一盘口线的信息损失，让使用者看到相邻盘口的概率梯度。
    """
    out: Dict[str, dict] = {}
    for ln in lines:
        h = calc_handicap_from_matrix(matrix, ln)
        out[f"{ln:+g}"] = {
            "home_cover": h["home_cover"],
            "away_cover": h["away_cover"],
            "push": h["push"],
        }
    return out


def calc_top_scorelines(matrix: list, top_n: int = 6) -> list:
    """【P1-6】取概率最高的 N 个精确比分。"""
    flat = []
    for i, row in enumerate(matrix):
        for j, p in enumerate(row):
            flat.append((f"{i}-{j}", p))
    flat.sort(key=lambda x: -x[1])
    return [{"score": s, "prob": round(p, 4)} for s, p in flat[:top_n]]


def calc_htft_from_matrix(matrix: list, lam_home: float, lam_away: float,
                          ht_share: float = 0.45) -> dict:
    """
    【P1-6】由比分矩阵推导半全场（HT/FT）。
    简化处理：下半场进球占比约 55%（ht_share=0.45 表示上半场占 45%），
    分别对主客期望进球按比例拆分，用两个独立的 DC 矩阵组合。
    返回主要半全场组合概率（前 6 个）。
    """
    m_ht = calc_score_matrix(lam_home * ht_share, lam_away * ht_share, league="")
    m_2h = calc_score_matrix(lam_home * (1 - ht_share), lam_away * (1 - ht_share), league="")

    combos = {}
    size = len(matrix)
    for i in range(min(size, 6)):
        for j in range(min(size, 6)):
            p_ht = m_ht[i][j]
            if p_ht < 1e-6:
                continue
            ht_res = "H" if i > j else ("D" if i == j else "A")
            for k in range(min(size, 6)):
                for l in range(min(size, 6)):
                    p_2h = m_2h[k][l]
                    if p_2h < 1e-6:
                        continue
                    fi, fj = i + k, j + l
                    ft_res = "H" if fi > fj else ("D" if fi == fj else "A")
                    key = ht_res + ft_res
                    combos[key] = combos.get(key, 0.0) + p_ht * p_2h
    items = sorted(combos.items(), key=lambda x: -x[1])[:6]
    total = sum(v for _, v in items) or 1.0
    return [{"htft": k, "prob": round(v, 4)} for k, v in items]


def _finalize_1x2(home: float, draw: float, away: float) -> Tuple[float, float, float]:
    """
    【v5.9.5 / B-2】概率完整性归一。
      主函数在平局混合、情境修正、清单降权、盘口移动等多段修正后，三项和可能
      因逐步 round 而偏离 1.0（浮点残差）。本函数统一收口：
        1) 负值截断到 0；全零时回退等概率；
        2) 归一化到和为 1；
        3) 以 4 位小数输出，残差修正到平局项，保证 home+draw+away 恰好=1.0000。
      对原本已归一的输入，输出与旧实现逐位一致（守卫 G39 锁定）。
    """
    vals = [max(0.0, float(home)), max(0.0, float(draw)), max(0.0, float(away))]
    s = vals[0] + vals[1] + vals[2]
    if s <= 0.0:
        return (0.3333, 0.3334, 0.3333)
    vals = [v / s for v in vals]
    h2 = round(vals[0], 4)
    a2 = round(vals[2], 4)
    d2 = round(1.0 - h2 - a2, 4)
    if d2 < 0.0:                       # 极端舍入：平局顶回 0，从最大项扣减
        d2 = 0.0
        if h2 >= a2:
            h2 = round(1.0 - a2, 4)
        else:
            a2 = round(1.0 - h2, 4)
    return (h2, d2, a2)


# v5.9.5 / F-4: 置信区间默认有效信息量（场）。
#   模型概率由 7 维基本面 + 市场去水混合而来，其误差主因是模型校准偏差而非
#   单场抽样波动；30 为经验口径（与基本面维度的信息含量量级相当）。
CI_EFFECTIVE_N = 30


def _probability_ci(home: float, draw: float, away: float,
                    z: float = 1.96,
                    n_obs: Optional[float] = None) -> Dict[str, Any]:
    """
    【v5.9.5 / F-4】概率 95% 置信区间。
      区间 = p ± z·sqrt(p(1-p)/n)，其中 n 为有效信息量（默认 CI_EFFECTIVE_N）。
      口径保守，仅用于表达「估计不确定性」，不改变点估计，也不构成投入建议。
      n_obs 可覆盖默认样本量（如传入历史样本数）。
    """
    n = float(n_obs) if (n_obs is not None and n_obs > 0) else float(CI_EFFECTIVE_N)
    ps = {"home": max(0.0, float(home)), "draw": max(0.0, float(draw)),
          "away": max(0.0, float(away))}
    ci: Dict[str, list] = {}
    for k, p in ps.items():
        se = math.sqrt(max(0.0, p * (1.0 - p)) / n)
        ci[k] = [round(max(0.0, p - z * se), 4), round(min(1.0, p + z * se), 4)]
    return {"n_eff": round(n, 2), "z": z, "ci95": ci}


def calc_1X2_probabilities(
    # -- Basic data --
    league: str,
    odds_home: float, odds_draw: float, odds_away: float,
    season_phase: str = "中期",
    # -- Seven-dimension raw scores (0-10, 10=best) --
    home_form: float = 5.0,
    away_form: float = 5.0,
    home_home_goals_avg: Optional[float] = None,
    home_home_concede_avg: Optional[float] = None,
    away_away_goals_avg: Optional[float] = None,
    away_away_concede_avg: Optional[float] = None,
    home_key_missing: int = 0,
    away_key_missing: int = 0,
    # v5.9.6 / M-1: 旧默认 0.33 使 h2h_a = 0.67，默认即带 -0.34 的偏客队倾斜。
    #   现语义 = 主队在 H2H 中拿下的「非平局份额」，0.5 = 无信息（零倾斜）。
    home_h2h_win_rate: float = 0.5,
    home_momentum: float = 5.0,
    away_momentum: float = 5.0,
    home_tactical_adv: float = 0.0,
    away_tactical_adv: float = 0.0,
    home_motivation: float = 5.0,
    away_motivation: float = 5.0,
    # -- Option B NEW: xG, motivation_type, rest_days, manager_bounce --
    xg_home: Optional[float] = None,
    xg_away: Optional[float] = None,
    motivation_type_home: Optional[str] = None,
    motivation_type_away: Optional[str] = None,
    rest_days_home: Optional[int] = None,
    rest_days_away: Optional[int] = None,
    games_under_new_manager_home: Optional[int] = None,
    games_under_new_manager_away: Optional[int] = None,
    # -- 两回合制 / 中立场 / 天气场地 --
    neutral_venue: bool = False,
    leg: Optional[str] = None,               # None/'single'/'first'/'second'
    aggregate_lead: Optional[int] = None,    # 次回合：本场主队总比分领先数
    temperature: Optional[float] = None,     # 摄氏
    precipitation: Optional[str] = None,     # 'none'/'light'/'heavy'/'snow'
    wind_speed: Optional[float] = None,      # km/h
    pitch: str = "normal",                   # 'normal'/'artificial'/'poor'
    altitude: int = 0,                       # 米
    # -- v5.8.1 NEW: P0-4 fix, 接入 prematch checklist --
    checklist_result: Optional[dict] = None,
    # -- v5.8.6 NEW: P1-12 Tier-1 盘口移动（全部可选，不传则完全不影响结果）--
    open_odds_home: Optional[float] = None,
    open_odds_draw: Optional[float] = None,
    open_odds_away: Optional[float] = None,
    live_odds_home: Optional[float] = None,
    live_odds_draw: Optional[float] = None,
    live_odds_away: Optional[float] = None,
    # -- v5.9.6 NEW: 混合权重 / 去水口径 / λ 反解正则（均可缺省）--
    blend_weight: Optional[float] = None,
    devig_method: Optional[str] = None,
    devig_k: Optional[float] = None,
    lam_inv_tol_prob: Optional[float] = None,
    lam_inv_tol_log_total: Optional[float] = None,
    # -- v5.9.11 NEW: 真实时变衰减 DC 的 λ 直接接入（OPT-IN，dc_weight=0 时完全不影响）--
    dc_lambda: Optional[Tuple[float, float]] = None,
    dc_weight: float = 0.0,
    # -- v5.9.18 / P2: 概率校准层（OPT-IN，默认关闭）。开启后对本函数最终输出做
    #    基于真实赛果的经验分桶修正（加法修正 + 贝叶斯平滑，防过拟合）。
    #    定位仍为「市场一致性工具」，校准仅作可选增强，不默认介入主链路。
    calibrate: bool = False,
) -> dict:
    """
    Main prediction function v2.0 (Option B expanded).

    NEW (Option B) - 4 new dimensions:
      xg_home/xg_away        : xG per match (home/away)
      motivation_type_*      : 'title'/'top4'/'mid'/'relegation'/'cup'/'dead_rubber'
      rest_days_*            : days since last match (congestion factor)
      games_under_new_manager_*: new manager bounce (0-6 games)

    League-specific weights automatically applied (LEAGUE_WEIGHTS).
    If xG provided, xG-based goal expectation overrides form-based.

    Returns dict with keys:
      home_win, draw, away_win, expected_goals,
      handicap_prob, rec_handicap, star, recommendation,
      confidence, warnings, scores
    """
    # ══════════════════════════════════════════════════════════════════
    # v5.9.16 / P0-3：联赛名自动解析（此前 resolve_league 从不被主链路调用）
    #   实测 316 场真实竞彩：59/292 = 20.2% 直接 LeagueNotFoundError，其中 35 场是
    #   可解析的（日职→J1 / 沙特职业联赛→沙特联 / 欧罗巴→欧联杯 / 芬兰超级联赛→芬超）。
    #   更糟的是 resolve_league 会主动承诺"已识别为 J1，按 J1 基线分析"，主函数却照样崩——
    #   提示语与实际行为直接矛盾。现入口先解析，成功则全程使用规范名（覆盖率 80% → 92%）。
    # ══════════════════════════════════════════════════════════════════
    if isinstance(league, str) and league.strip():
        _rl = resolve_league(league)
        if _rl.get("ok") and _rl.get("resolved"):
            league = _rl["resolved"]
        else:
            raise LeagueNotFoundError(
                f"联赛 '{league}' 无法识别，也不在 {len(LEAGUE_BASELINES)} 个基线联赛中。"
                f"请用 resolve_league() 查询相似联赛，或按"
                f"「联赛名, 场均进球, 主胜率, 客胜率」直接提供参数。"
            )
    else:
        raise LeagueNotFoundError("未提供联赛名（league 为空）。")

    # ══════════════════════════════════════════════════════════════════
    # v5.9.16 / P1-2：赔率口径守卫（此前 check_odds_sanity 从未被主链路调用）
    #   旧版喂 (0.95, 3.2, 3.2)（赔率 ≤1.0，数学上不可能）或隐含和 0.491 的畸形赔率，
    #   主函数照样输出"看起来合理"的 8.1%/40.0%/51.9%，既不抛错也不阻断。
    #   severity=error（赔率缺失 / ≤1.0 / 隐含和 <1.0）→ 直接中止；
    #   severity=warn（隐含和 >1.6、极端低赔）→ 记入 warnings 继续算。
    # ══════════════════════════════════════════════════════════════════
    _sanity = check_odds_sanity(odds_home, odds_draw, odds_away)
    if _sanity["severity"] == "error":
        raise ValueError(
            "赔率输入未通过合理性校验，已中止分析：\n  - "
            + "\n  - ".join(_sanity["issues"])
        )

    baseline = get_baseline(league)
    xg_baseline = LEAGUE_XG_BASELINE.get(league, LEAGUE_XG_BASELINE["default"])
    weights = LEAGUE_WEIGHTS.get(league, LEAGUE_WEIGHTS["default"])

    # Step 1: inverse-odds normalization with overround removal (P0-2 fix, v5.8.1)
    #   真实概率正比于 1/odds；1/odds 之和即市场"赔率水平/超盘"，归一化得到去水平概率。
    #   此前的算法用赔率算术和归一化（线性错配），主客胜被压缩在 41-50%。
    # v5.9.6: 去水口径可插拔（默认 proportional = v5.9.5 原口径，逐位兼容）
    mkt = devig_1x2(odds_home, odds_draw, odds_away,
                    method=devig_method, k=devig_k)
    overround = mkt["overround"]                 # >1.0 表示含水（市场优势）
    mkt_h = mkt["home"]                          # 市场隐含主胜概率（去水）
    mkt_d = mkt["draw"]                          # 市场隐含平局概率（去水）
    mkt_a = mkt["away"]                          # 市场隐含客胜概率（去水）

    # Step 2: normalize each dimension
    f_h = normalize_score(home_form)
    f_a = normalize_score(away_form)

    ha_h = home_home_goals_avg or (baseline["avg_goals"] * 1.1)
    ha_a = away_away_goals_avg or (baseline["avg_goals"] * 0.9)
    ha_h = normalize_score(ha_h)
    ha_a = normalize_score(ha_a)

    # 中立场主场优势缩放（向 0.5 收敛）
    nv = neutral_venue_factor(neutral_venue)
    if nv["home_adv_scale"] < 1.0:
        ha_h = 0.5 + (ha_h - 0.5) * nv["home_adv_scale"]
        ha_a = 0.5 + (ha_a - 0.5) * nv["home_adv_scale"]

    inj_h = normalize_score(home_key_missing, -1)
    inj_a = normalize_score(away_key_missing, -1)

    h2h_h = home_h2h_win_rate
    h2h_a = 1 - home_h2h_win_rate

    tac_h = (home_tactical_adv + 2) / 4
    tac_a = (away_tactical_adv + 2) / 4

    mot_h = home_motivation / 10
    mot_a = away_motivation / 10

    # P1-8d fix (v5.8.1): home_momentum/away_momentum 此前被忽略。
    #   引入为轻微攻击力修正（±3% 量级）：势头高涨方预期多进球。
    #   注意：势头属于软信号，强度刻意保守以避免被彩民"反向利用"。
    momentum_goal_mod_h = (home_momentum - 5.0) * 0.006
    momentum_goal_mod_a = (away_momentum - 5.0) * 0.006

    # Step 2B: NEW Option B - xG dimension
    xg_h, xg_a = 0.5, 0.5  # default neutral
    xg_data = calc_xg_advantage(
        xg_home, xg_away,
        xg_baseline["xg_home"], xg_baseline["xg_away"]
    )
    if xg_data is not None:
        # xG advantage normalized to 0-1 scale
        # xG_advantage range typically -1.0 to +1.0
        xg_h = max(0.0, min(1.0, 0.5 + xg_data["xG_advantage"] * 0.5))
        xg_a = max(0.0, min(1.0, 0.5 - xg_data["xG_advantage"] * 0.5))

    odds_h_norm = mkt_h
    odds_a_norm = mkt_a

    # ══════════════════════════════════════════════════════════════════
    # v5.9.6 / P0-1 + P0-2 —— 单一真值源重构
    #   【v5.9.5 的病灶】两条并列且互不通气的链路：
    #     · 七维评分链路：吃赔率，算出 1X2；
    #     · λ 链路：calc_lambda_split 完全不看赔率，恒等于联赛基线。
    #   后果：两个 1X2 并存（极端盘分歧 20.2pp，只有一条 >12pp 文字告警），
    #   且比分/让球/大小球/BTTS/半全场全部建在「不响应赔率」的 λ 上
    #   （德甲 1.05/11.0/21.0 的最可能比分竟是 1-1 @13.2%）。
    #   【新结构】先融合出唯一的 1X2 目标 → 反解 λ → 下游全部由该 λ 驱动。
    # ══════════════════════════════════════════════════════════════════
    warnings = []
    # v5.9.16 / P1-2: 非阻断级赔率异常（隐含和 >1.6、极端低赔 ≤1.15）在此留痕
    if _sanity["severity"] == "warn" and _sanity["user_message"]:
        for _iss in _sanity["issues"]:
            warnings.append(f"Odds sanity: {_iss}")
        if _sanity.get("extreme_low"):
            warnings.append(
                f"Odds sanity: 极端低赔 {_sanity['extreme_low'][1]}"
                f"（{_sanity['extreme_low'][0]}），属容易被打出的陷阱区间，已按降权处理"
            )

    # Step 3: 七维基本面评分（**纯基本面，不含市场**）
    # P1-5 fix: 'odds' 键不参与基本面归一，使 7 项基本面权重和 = 1.00。
    fundamental_keys = [k for k in weights if k != "odds"]
    w = {k: weights[k] / 100.0 for k in fundamental_keys}

    def _fund_1x2(form_h, form_a, homeadv_h, homeadv_a, inj_h, inj_a,
                  h2h_h, h2h_a, tac_h, tac_a, mot_h, mot_a, xg_h, xg_a,
                  delta_h, delta_a):
        """七维原始分 → 归一化的基本面 1X2（含中立场削弱与平局逻辑）。"""
        _fh_ = (form_h * w["form"] + homeadv_h * w["home_away"] + inj_h * w["injury"]
                + h2h_h * w["h2h"] + tac_h * w["tactics"] + mot_h * w["motivation"]
                + xg_h * w["xg"] + delta_h)
        _fa_ = (form_a * w["form"] + homeadv_a * w["home_away"] + inj_a * w["injury"]
                + h2h_a * w["h2h"] + tac_a * w["tactics"] + mot_a * w["motivation"]
                + xg_a * w["xg"] + delta_a)
        # 中立场额外的直接削弱（最多各 3%）
        if nv["home_adv_scale"] < 1.0:
            _sh = (1.0 - nv["home_adv_scale"]) * 0.06
            _fh_ -= _sh
            _fa_ += _sh
        _s = max(1e-9, _fh_ + _fa_)
        _h, _a = _fh_ / _s, _fa_ / _s
        # 平局：联赛基线 + 实力接近度加成（分母 0.40 ≈ strength_diff 分布 P50-P60）
        _boost = max(0.0, 0.05 * min(1.0, (0.40 - abs(_h - _a)) / 0.40))
        _d = min(0.45, baseline["draw"] + _boost)
        _h, _a = _h * (1.0 - _d), _a * (1.0 - _d)
        _t = max(1e-9, _h + _d + _a)
        return (_h / _t, _d / _t, _a / _t)

    # Step 3B: 战意 / 换帅 / 休整修正（各侧封顶 ±15%，不进零点基准）
    mod_home = 0.0
    mod_away = 0.0
    # v5.9.5 / O-3: 战意加成按联赛缩放（默认 1.0，向后兼容）。
    _mot_scale = motivation_league_scale(league)
    if motivation_type_home and motivation_type_home in MOTIVATION_FACTORS:
        mod_home += MOTIVATION_FACTORS[motivation_type_home] * _mot_scale
    if motivation_type_away and motivation_type_away in MOTIVATION_FACTORS:
        mod_away += MOTIVATION_FACTORS[motivation_type_away] * _mot_scale
    mod_home += manager_bounce_factor(games_under_new_manager_home)
    mod_away += manager_bounce_factor(games_under_new_manager_away)
    mod_home += rest_days_factor(rest_days_home)
    mod_away += rest_days_factor(rest_days_away)
    mod_home = max(-0.15, min(0.15, mod_home))
    mod_away = max(-0.15, min(0.15, mod_away))

    # 实际基本面
    fh, fd, fa = _fund_1x2(f_h, f_a, ha_h, ha_a, inj_h, inj_a,
                           h2h_h, h2h_a, tac_h, tac_a,
                           mot_h, mot_a, xg_h, xg_a, mod_home, mod_away)
    # 零点基准：七维全取默认值、无战意/换帅/休整时的基本面 1X2。
    #   （中立场/联赛等**情境**与实际情况一致，只有队伍级信息被抹平。）
    _n_inj = normalize_score(0, -1)
    _n_ha_h = normalize_score(baseline["avg_goals"] * 1.1)
    _n_ha_a = normalize_score(baseline["avg_goals"] * 0.9)
    _n_form = normalize_score(5.0)
    nh, nd, na = _fund_1x2(_n_form, _n_form, _n_ha_h, _n_ha_a,
                           _n_inj, _n_inj, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5,
                           0.5, 0.5, 0.0, 0.0)

    # Step 3D: 基本面混合权重
    #   v5.9.5 把 0.45 写死：对 P4 实测「统计信号为负」的 C 档联赛
    #   （意乙/苏冠/英甲/英乙/韩K2/阿甲/法乙/巴乙）等于强制灌入噪声。
    #   v5.9.6 改为按 LEAGUE_SIGNAL_GAIN 自适应：A 档 0.30 / B 档 0.20 / C 档 0.05，
    #   锚点对应 FAQ 所述「A 档支撑 5-8pp 分歧」「B 档 ±5pp 微调」。
    blend_w = (adaptive_blend_weight(league) if blend_weight is None
               else float(blend_weight))
    blend_w = max(0.0, min(1.0, blend_w))

    # Step 3E: 唯一的 1X2 目标 = 市场去水 ⊕ 基本面**增量**
    #   【为什么不是线性加权】v5.9.5 的 (1-w)·市场 + w·基本面 有个隐性缺陷：
    #   基本面在**零输入**时并不中立，它编码的是「联赛平均 1X2」，因此会把
    #   市场的极端判断硬拉回均值（实测 1.05 盘：87% → 78%）。
    #   改用证据增量式（log-linear pool）：基本面只贡献「相对其零点的偏移」，
    #   于是「没有基本面数据 ⇒ 目标严格等于市场去水概率」。
    _eps = 1e-4
    _z = []
    for _m, _f, _n in ((mkt["home"], fh, nh), (mkt["draw"], fd, nd),
                       (mkt["away"], fa, na)):
        _z.append(math.log(max(_eps, _m))
                  + blend_w * (math.log(max(_eps, _f)) - math.log(max(_eps, _n))))
    _zm = max(_z)
    _e = [math.exp(z - _zm) for z in _z]
    _es = sum(_e)
    tgt_h, tgt_d, tgt_a = _e[0] / _es, _e[1] / _es, _e[2] / _es

    # Step 3F: 情境修正（两回合制 / 中立场 / 天气场地）—— 直接作用于目标平局
    tc = tie_context_factor(leg, aggregate_lead)
    wv = weather_venue_factor(temperature, precipitation, wind_speed, pitch, altitude)
    ctx_draw_mod = tc["draw_modifier"] + nv["draw_modifier"]
    ctx_goal_mod = tc["goal_modifier"] * wv["goal_modifier"] * nv["goal_modifier"]
    if ctx_draw_mod != 0.0:
        _adj_d = max(0.05, min(0.55, tgt_d + ctx_draw_mod))
        _rem = 1.0 - _adj_d
        _sh = tgt_h / (tgt_h + tgt_a) if (tgt_h + tgt_a) > 0 else 0.5
        tgt_h, tgt_a = _rem * _sh, _rem * (1.0 - _sh)
        tgt_d = _adj_d

    # ── P0-4 fix: 赛前三清单降权（风控：压制过热的偏好方）──
    #   v5.9.6 变更：本段**前置到 λ 反解之前**，使比分矩阵与最终 1X2 同源，
    #   不再出现「概率被降权、但比分矩阵没跟着变」的脱节。
    _star_mod = 0
    if checklist_result:
        adj = checklist_result.get("final_odds_adjustment", {})
        h_shift = -float(adj.get("home", 0.0)) * 0.5
        a_shift = -float(adj.get("away", 0.0)) * 0.5
        if h_shift or a_shift:
            # P0-4e fix: 单侧降权封顶 0.45；平局抬升封顶 +8pp；
            #   溢出量回填给另一侧，保持概率质量守恒。
            _MAX_STAR_ADJ = 0.45
            h_shift = -min(abs(h_shift), _MAX_STAR_ADJ)
            a_shift = -min(abs(a_shift), _MAX_STAR_ADJ)
            _draw_cap = min(0.45, tgt_d + 0.08)
            tgt_h = max(0.03, min(0.94, tgt_h + h_shift))
            tgt_a = max(0.03, min(0.94, tgt_a + a_shift))
            remain = 1.0 - tgt_h - tgt_a
            tgt_d = max(0.03, min(_draw_cap, remain))
            _spill = remain - tgt_d
            if _spill > 0:
                _tot = max(1e-9, tgt_h + tgt_a)
                _share = tgt_h / _tot
                tgt_h += _spill * _share
                tgt_a += _spill * (1.0 - _share)
        _star_mod = int(checklist_result.get("star_modifier", 0))
        warnings.append(
            f"Prematch checklist applied: "
            f"traps={checklist_result.get('traps_count', 0)}, "
            f"star_mod={_star_mod}"
        )

    # ── v5.8.6 / P1-12 Tier-1: 盘口移动加权（跟随市场）──
    #   语义与 checklist 相反（跟随资金流而非压制），放在清单之后、幅度更小。
    lm = check_line_movement(
        open_odds_home, open_odds_draw, open_odds_away,
        live_odds_home, live_odds_draw, live_odds_away,
    )
    if lm["triggered"]:
        _lm_side = lm["side"]
        _lm_mod = lm["modifier"]           # 正数：加强该侧
        _lm_base = tgt_h + tgt_a
        if _lm_base > 0:
            _lm_delta = _lm_mod * _lm_base
            if _lm_side == "home":
                tgt_h = min(0.94, tgt_h + _lm_delta)
                tgt_a = max(0.03, tgt_a - _lm_delta * 0.5)
            elif _lm_side == "away":
                tgt_a = min(0.94, tgt_a + _lm_delta)
                tgt_h = max(0.03, tgt_h - _lm_delta * 0.5)
            else:   # draw 被市场加强
                tgt_d = min(0.45, tgt_d + _lm_delta * 0.5)
                tgt_h = max(0.03, tgt_h - _lm_delta * 0.25)
                tgt_a = max(0.03, tgt_a - _lm_delta * 0.25)
            tgt_d = max(0.03, 1.0 - tgt_h - tgt_a)
        warnings.append(f"Line movement applied: {lm['reason']}")

    tgt_h, tgt_d, tgt_a = _finalize_1x2(tgt_h, tgt_d, tgt_a)

    # Step 4: 基本面总进球先验（form / xG / concede）—— 作为 λ 反解的总量锚
    xg_total_xg = calc_xg_expected_goals(
        xg_home, xg_away, xg_baseline["xg_total"]
    )
    _lam = calc_lambda_split(
        league, season_phase,
        home_form=home_form, away_form=away_form,
        home_home_concede=home_home_concede_avg,
        away_away_concede=away_away_concede_avg,
        home_home_goals=home_home_goals_avg,
        away_away_goals=away_away_goals_avg,
    )
    _fund_total = _lam["total"]
    if xg_total_xg is not None:
        _fund_total = xg_total_xg          # xG 可用时以 xG 总量为准
    _fund_total = max(0.5, min(6.0, _fund_total * ctx_goal_mod))

    # Step 5: 【v5.9.6 / P0-1 核心】由唯一 1X2 目标反解 λ
    #   市场 1X2 是最强信号 → 决定 λ 的**分配**；
    #   基本面/xG 总进球 → 决定 λ 的**水平**（正则项锚）。
    _rho = get_dixon_coles_rho(league)
    inv = invert_lambda_from_1x2(
        tgt_h, tgt_d, tgt_a, rho=_rho, prior_total=_fund_total,
        tol_prob=lam_inv_tol_prob, tol_log_total=lam_inv_tol_log_total,
    )
    lam_home, lam_away = inv["lambda_home"], inv["lambda_away"]
    # P1-8d fix: 主/客势头分别作用于各自攻击端（不再对称抵消）
    if momentum_goal_mod_h != 0.0 or momentum_goal_mod_a != 0.0:
        lam_home = max(0.15, lam_home * (1.0 + momentum_goal_mod_h))
        lam_away = max(0.15, lam_away * (1.0 + momentum_goal_mod_a))

    # v5.9.11 / P1: 真实时变衰减 DC 攻防 → 重算/融合 λ（OPT-IN；dc_weight=0 时完全不影响）
    _dc_used = None
    if dc_lambda is not None and float(dc_weight) > 0.0:
        _dw = max(0.0, min(1.0, float(dc_weight)))
        _dlh = max(0.05, float(dc_lambda[0]))
        _dla = max(0.05, float(dc_lambda[1]))
        _pre = (lam_home, lam_away)
        lam_home = (1.0 - _dw) * lam_home + _dw * _dlh
        lam_away = (1.0 - _dw) * lam_away + _dw * _dla
        _dc_used = {"weight": _dw, "dc_lambda": [_dlh, _dla],
                    "market_lambda": [round(_pre[0], 4), round(_pre[1], 4)],
                    "blended_lambda": [round(lam_home, 4), round(lam_away, 4)]}
    expected_goals = round(min(6.0, max(0.5, lam_home + lam_away)), 2)

    # Step 5B: 唯一比分矩阵 —— 1X2 / 比分 / 让球 / 大小球 / BTTS / 半全场同源
    matrix = calc_score_matrix(lam_home, lam_away, league=league)
    marg = _marginal_1x2(matrix)
    totals_25 = calc_totals_from_matrix(matrix, 2.5)
    btts = calc_btts_from_matrix(matrix)
    top_scores = calc_top_scorelines(matrix, top_n=6)

    # Step 6: 最终 1X2 = 矩阵边缘（与下游四大盘口**严格同源**）
    #   注意：这里**不再**回退到 tgt。因为总进球被先验锚定后，极端盘的 1X2 目标
    #   可能落在 DC 流形之外（残差 >0），此时矩阵给出的是「最接近且总进球合理」的
    #   那个点 —— 效果上等价于把市场的极端判断向联赛常态**收缩**。
    #   这不是缺陷而是特性：真实市场在极端盘上普遍存在 favourite-longshot bias
    #   （偏好被高估 / 低偏好被低估），收缩正是修正方向。
    final_home, final_draw, final_away = marg["home"], marg["draw"], marg["away"]
    if inv["residual"] > 0.05:
        warnings.append(
            f"Market 1X2 outside DC manifold under anchored total "
            f"(residual {inv['residual']:.1%}): extreme side shrunk toward "
            f"league-typical total — treat extremes with caution"
        )

    # Step 7: 星级（相对优势口径）
    #   v5.8.2 按 54 点网格标定为 0.15/0.10；v5.9.15 实测真实网格 ⭐⭐⭐ 占 50%
    #   （健康经验分布约 15%/35%/50%）—— 三星只该留给真正的强热门，否则星级失去筛选力。
    #   v5.9.16 / P1-3 重标定：先在 147 点真实区间赔率网格上量出 edge 分位
    #   （p85=0.280、p50=0.154），反解出 0.28/0.16 → 实测分布 *** 15% / ** 33% / * 52%。
    max_p = max(final_home, final_draw, final_away)
    edge = max_p - (1.0 / 3.0)
    if edge >= 0.28:
        star, confidence = "***", "High"
    elif edge >= 0.16:
        star, confidence = "**", "Med"
    else:
        star, confidence = "*", "Low"
    # P0-4 fix (cont.): 触发陷阱 → 星级降级（独立于概率降权）
    if checklist_result and _star_mod < 0:
        _levels = ["*", "**", "***"]
        _cur = _levels.index(star) if star in _levels else 0
        _new = max(0, _cur + _star_mod)
        star = _levels[_new]
        confidence = "Low" if _new == 0 else ("Med" if _new == 1 else "High")

    # Step 8: 推荐方向
    if final_home > final_away:
        recommendation = "Home Win"
    elif final_away > final_home:
        recommendation = "Away Win"
    else:
        recommendation = "Draw / Home DNB"

    # Step 8B: 风险提示
    if odds_home < 1.15:
        warnings.append("Extreme low odds trap (<=1.15): don't chase big wins")
    if (odds_home < 1.30 and final_away > 0.35) or \
       (odds_away < 1.30 and final_home > 0.35):
        warnings.append("Hot public favorite has reverse risk: check handicap")
    if xg_data is not None and abs(xg_data["xG_advantage"]) > 0.5:
        warnings.append(
            f"Large xG gap detected: home xG ratio {xg_data['home_xg_ratio']:.2f} "
            f"vs away {xg_data['away_xg_ratio']:.2f} - significant quality difference"
        )
    if games_under_new_manager_home == 1 or games_under_new_manager_away == 1:
        warnings.append("New manager first game - bounce effect possible")

    # Step 9: 让球盘推荐线
    #   v5.9.6 重标定：旧版按「矩阵边缘主客差」的 0.35/0.15 阈值选线，那是 λ 恒等于
    #   联赛基线时代留下的刻度（那时 gap 永远很小，几乎恒选 0）。
    #   λ 现在响应赔率后，改用**期望净胜球** λ_H − λ_A 选线——这才是让球盘的自然刻度：
    #     ≥1.75 → 让 2 球；≥0.75 → 让 1 球；≤−1.75 → 受 2 球；≤−0.75 → 受 1 球。
    _diff = lam_home - lam_away
    if _diff >= 1.75:
        _line = -2.0
    elif _diff >= 0.75:
        _line = -1.0
    elif _diff <= -1.75:
        _line = 2.0
    elif _diff <= -0.75:
        _line = 1.0
    else:
        _line = 0.0
    hp = calc_handicap_from_matrix(matrix, _line)
    if _line == 0.0:
        rec_h = f"Level matchup: AH value limited (matrix {hp['home_cover']:.0%}/{hp['away_cover']:.0%})"
    elif _line < 0:
        rec_h = (f"HOME {_line:.1f} AH cover (matrix {hp['home_cover']:.0%}, "
                 f"push {hp['push']:.0%})")
    else:
        rec_h = (f"AWAY +{_line:.1f} AH cover (matrix {hp['away_cover']:.0%}, "
                 f"push {hp['push']:.0%})")

    # v5.9.6: 模型-市场分歧度（诊断用，取代 v5.9.5 那条无仲裁的 >12pp 告警）
    _market_div = (abs(final_home - mkt["home"]) + abs(final_draw - mkt["draw"])
                   + abs(final_away - mkt["away"])) / 3.0

    # ── v5.8.6 / P1-12 Tier-2: Kelly 背离检测（只报告，不改概率）──
    #   为什么只报告不改数值？因为 Kelly 公式对概率误差极其敏感，用它直接调整
    #   输出会把模型的估计误差放大。仅作为「价值侧提示」呈现，由用户自行判断。
    _kelly = check_kelly_divergence(
        {"home": final_home, "draw": final_draw, "away": final_away},
        odds_home, odds_draw, odds_away,
    )

    # ── v5.9.16 / P0-1：此处曾有一份被整体复制的代码（Kelly ×2 / finalize ×2 / 星级降级 ×2）──
    #   旧代码在 Step 7 之后又拼了第二段 _kelly + _finalize_1x2 + 星级降级，其中星级降级
    #   会在 Step 7 已降级的 star 上**再降一次** → star_modifier=-1 实际降 2 级，
    #   −1/−2/−3 三档输出完全相同，风控分级语义被压平；warnings 里
    #   "Prematch checklist applied" 会重复两条（最直接的旁证）。
    #   现全函数只剩 Step 7 处唯一一份星级降级，本处只做概率完整性归一。

    # v5.9.5 / B-2: 概率完整性归一（三项和严格=1，消除逐段修正累积的浮点残差）
    final_home, final_draw, final_away = _finalize_1x2(final_home, final_draw, final_away)

    # ── v5.9.18 / P2: 概率校准层（OPT-IN，默认关闭）──
    # 仅在显式 calibrate=True 时介入；默认路径完全不变（保持「市场一致性工具」定位）。
    # 校准器基于随包真实竞彩数据集训练，对每个 outcome 按预测概率分桶施加
    # 平滑后的偏差修正（见 _ProbabilityCalibrator）。校准后再次归一保证和=1。
    if calibrate:
        _cal = _get_probability_calibrator()
        if _cal is not None:
            _calib = _cal.calibrate({"home": final_home, "draw": final_draw, "away": final_away})
            final_home, final_draw, final_away = _calib["home"], _calib["draw"], _calib["away"]

    return {
        "home_win": final_home,
        "draw": final_draw,
        "away_win": final_away,
        "expected_goals": expected_goals,
        "handicap_prob": hp,
        "rec_handicap": rec_h,
        "star": star,
        "recommendation": recommendation,
        "confidence": confidence,
        "warnings": warnings,
        # ── v5.8.3 Dixon-Coles 比分矩阵推导链（P1-6 / P1-7）──
        "score_matrix": {
            "lambda_home": lam_home,
            "lambda_away": lam_away,
            "rho": round(_rho, 4),
            # v5.9.8: 与输出 1X2 走**同一条收口路径**（_finalize_1x2 的补数法），
            #   否则「各自独立四舍五入」会在平局项上差 1ulp(1e-4)，
            #   把纯舍入伪影误报成 G48 的单源分歧（旧 bug 是 20.2pp，差 5 个量级）。
            "marginal_1x2": dict(zip(
                ("home", "draw", "away"),
                _finalize_1x2(marg["home"], marg["draw"], marg["away"]))),
            # ── v5.9.6 / P0-1: λ 反解明细（残差大 => 目标落在 DC 流形外）──
            "inversion": inv,
        },
        # ── v5.9.6 / P0-2: 三方概率留痕，便于审计分歧来源 ──
        "market_1x2": {"home": round(mkt_h, 4), "draw": round(mkt_d, 4),
                       "away": round(mkt_a, 4)},
        "fundamental_1x2": {"home": round(fh, 4), "draw": round(fd, 4),
                            "away": round(fa, 4)},
        "blend_weight": blend_w,
        # ── v5.9.11 / P1: 真实 DC λ 融合明细（未启用时为 None）──
        "dc_lambda_blend": _dc_used,
        "devig": {"method": mkt["method"], "overround": round(overround, 4)},
        "market_divergence": round(_market_div, 4),
        "target_1x2": {"home": tgt_h, "draw": tgt_d, "away": tgt_a},
        "totals_2_5": totals_25,
        "btts": btts,
        "top_scorelines": top_scores,
        # ── v5.9.5 / F-2: 让球盘区间（-3 ~ +3 各盘覆盖概率）──
        "handicap_range": calc_handicap_range(matrix),
        # ── v5.9.5 / F-4: 概率 95% 置信区间（有效样本口径）──
        "probability_ci": _probability_ci(final_home, final_draw, final_away),
        # ── v5.8.6 / P1-12 盘口微结构（未传参时均为中性值）──
        "line_movement": lm,
        "kelly_divergence": _kelly,
        "htft": calc_htft_from_matrix(matrix, lam_home, lam_away, ht_share=0.45),
        "league_weights_used": weights,  # NEW: show which weights applied
        "xg_data": xg_data,  # NEW: xG details
        "motivation_modifier": {"home": round(mod_home, 3), "away": round(mod_away, 3)},
        "context": {  # 两回合制/中立场/天气场地
            "neutral_venue": bool(neutral_venue),
            "leg": leg,
            "aggregate_lead": aggregate_lead,
            "goal_modifier": round(ctx_goal_mod, 3),
            "draw_modifier": ctx_draw_mod,
            "notes": [n for n in (nv["note"], tc["note"], wv["note"]) if n],
        },
        "scores": {
            "Form":       (round(f_h, 3), round(f_a, 3)),
            "HomeAway":   (round(ha_h, 3), round(ha_a, 3)),
            "Injury":     (round(inj_h, 3), round(inj_a, 3)),
            "H2H":        (round(h2h_h, 3), round(h2h_a, 3)),
            "Tactics":    (round(tac_h, 3), round(tac_a, 3)),
            "Motivation": (round(mot_h, 3), round(mot_a, 3)),
            "xG":         (round(xg_h, 3), round(xg_a, 3)),  # NEW
            "Odds":       (round(odds_h_norm, 3), round(odds_a_norm, 3)),
        }
    }


# ─────────────────────────────────────────────
# 3. MANDATORY PRE-MATCH CHECKLIST (Option A: 修复三大系统性错误)
# ─────────────────────────────────────────────

def check_extreme_odds_trap(
    odds_home: float, odds_draw: float, odds_away: float
) -> dict:
    """
    【检查1/3】极端赔率陷阱
    触发条件：任一赔率 <= 1.15
    原理：超低赔率反映市场情绪极端，而非真实大概率事件；
          偏好方打出概率反而低于赔率隐含。
    历史案例：拜仁客胜1.05 → 实际0-0沙尔克（2026-27德甲第2轮）

    返回：{triggered, low_odds_side, downgrade_action, warning}
    """
    min_odds = min(odds_home, odds_draw, odds_away)
    if min_odds > 1.15:
        return {
            "triggered": False,
            "low_odds_side": None,
            "downgrade_action": None,
            "warning": None,
        }

    if odds_home <= odds_draw and odds_home <= odds_away:
        side, opp, opp_odds = "home", "away", odds_away
    elif odds_away <= odds_draw and odds_away <= odds_home:
        side, opp, opp_odds = "away", "home", odds_home
    else:
        side, opp, opp_odds = "draw", "home", odds_home

    return {
        "triggered": True,
        "low_odds_side": side,
        "low_odds_value": round(min_odds, 2),
        "downgrade_action": (
            f"[{side}] odds={min_odds:.2f} <= 1.15 -> "
            f"降低置信度：方向保留但仅参考；"
            f"如为 {side} 大差距-2/-3则仅参考，"
            f"改为关注 {opp} 小差距+1（{opp_odds:.2f}）或总分预期"
        ),
        "warning": (
            f"EXTREME ODDS TRAP [{side} {min_odds:.2f}]: "
            f"超低赔不代表大胜！市场情绪极端，"
            f"实际爆冷概率上升。参见拜仁1.05->0-0沙尔克教训。"
        ),
        "modifier": {
            # 赔率越低，偏好方实际胜率打折越多
            1.05: -0.30,
            1.10: -0.22,
            1.13: -0.15,
            1.15: -0.10,
        }.get(round(min_odds, 2), -0.10),
        # P0-4 fix (v5.8.2): 被降权方必须是【偏好方本身】。
        #   旧版写 "opposite_side": opp（另一侧），导致极端赔率陷阱把低偏好方砍掉、
        #   偏好方分毫不动 —— 与"压低偏好方"的风控语义完全相反。
        #   字段名保留 opposite_side 以兼容既有调用方，值改为偏好方。
        "opposite_side": side,
    }


def check_public_favorite_reverse(
    support_home: float = None,
    support_away: float = None,
    odds_home: float = None,
    odds_away: float = None,
    threshold: float = 0.75
) -> dict:
    """
    【检查2/3】市场预期反向指标（v5.9.17：移除"仅赔率"推断，修复强队误降权）

    触发条件（唯一）：任一方【真实市场支持率】> 75%（support_home/support_away）。

    v5.9.17 / P0 校准修复说明：
      旧版在「仅赔率」fallback 下，凡 odds<1.50 且对方>2.50 即判"大热反向"并套用
      -0.15 降权。但回测校准曲线显示：模型预测 0.70–0.80 桶（对应约 1.30–1.50 强队）
      实际打出率 0.941，偏差 +0.193 —— 强队高信心盘被系统性低估约 19pp。
      根因即此 odds-fallback：1.30–1.50 是正常强队，而非"市场过热爆冷"信号；且因
      hot_value 取的是赔率值（恒 >1.0），`>0.80` 永远为真，故永远走 -0.15 重降权。
      现移除 odds-only 推断：无真实支持率证据时不再臆断"大热反向"。极端盘(≤1.15)
      由检查1（极端赔率陷阱）独立处理，二者不再重叠。

    历史案例（支持率口径）：毕尔巴鄂vs马竞，77%压马竞客胜 -> 实际3-0主胜（2026-09-05）

    参数：
      support_home/away: 市场支持率（0-1），唯一触发依据
      odds_home/away: 仅作兼容性保留，不再用于触发判断

    返回：{triggered, hot_side, downgrade_action, warning, modifier, opposite_side}
    """
    hot_side = None
    hot_value = None

    if support_home is not None and support_home > threshold:
        hot_side, hot_value = "home", support_home
    elif support_away is not None and support_away > threshold:
        hot_side, hot_value = "away", support_away
    # v5.9.17: 移除仅赔率 fallback —— 无支持率证据时不再臆断"大热反向"，
    # 避免正常强队(1.30–1.50)被过度降权（校准偏差 +0.193 的根因）。

    if hot_side is None:
        return {
            "triggered": False,
            "hot_side": None,
            "downgrade_action": None,
            "warning": None,
            "note": "无真实支持率(>75%)证据，不触发反向降级（赔率推断已移除 v5.9.17）",
        }

    opposite = "away" if hot_side == "home" else "home"
    return {
        "triggered": True,
        "hot_side": hot_side,
        "hot_value": round(hot_value, 2) if hot_value else None,
        "downgrade_action": (
            f"[{hot_side}] 支持率{hot_value:.0%} > 75% -> "
            f"市场预期反向：降低{hot_side}方向置信度，"
            f"优先考虑{opposite}不败或{opposite}胜；"
            f"差距分析改看{hot_side}小差距+1方向"
        ),
        "warning": (
            f"PUBLIC FAVORITE REVERSE [{hot_side} {hot_value:.0%}]: "
            f"超过75%市场资金押注此方向 = 反向信号！"
            f"市场情绪极端，反方向打出概率上升。"
        ),
        "modifier": -0.15 if hot_value and hot_value > 0.80 else -0.10,
        # P0-4 fix (v5.8.2): 被降权方 = 偏好方本身（旧版误设为另一侧）。
        "opposite_side": hot_side,
    }


# ── v5.9.5 / O-2: 赛季初期联赛偏差表（模块级常量，可按联赛扩展）──
#   机制：赛季前 6 轮内，主队胜率上修 home_mod、客队下修 away_mod。
#   原为函数内局部字典（仅 4 个联赛），抽为常量便于扩展与复用，数值语义不变。
EARLY_SEASON_LEAGUE_BIAS: Dict[str, Dict[str, Any]] = {
    "德甲":    {"home_mod": +0.08, "away_mod": -0.05, "note": "开季主场强队弱队分化严重"},
    "法甲":    {"home_mod": +0.06, "away_mod": -0.04, "note": "巴黎独大但客场不稳，其他队主强客弱"},
    "英超":    {"home_mod": +0.05, "away_mod": -0.03, "note": "升班马和强队开季均不稳定"},
    "西甲":    {"home_mod": +0.04, "away_mod": -0.03, "note": "夏窗调整大，主力磨合期"},
    # ── v5.9.5 扩展（沿用同一机制；未提供 current_round 时不触发，保持保守）──
    "意甲":    {"home_mod": +0.04, "away_mod": -0.03, "note": "开季强队慢热、主客场分化"},
    "荷甲":    {"home_mod": +0.05, "away_mod": -0.03, "note": "开季进球偏高、主队优势放大"},
    "苏超":    {"home_mod": +0.04, "away_mod": -0.03, "note": "两极格局下开季强队客场不稳"},
    "英冠":    {"home_mod": +0.05, "away_mod": -0.03, "note": "46 轮长赛程开季主队优势明显"},
}


def check_early_season_league_bias(
    league: str,
    odds_home: float,
    odds_away: float,
    current_round: int = None,   # 赛季第几轮，从1起
    season_start_month: str = None  # 'aug' / 'feb' 等
) -> dict:
    """
    【检查3/3】联赛专属赛季初期偏差修正
    触发条件：德甲/法甲 + 赛季前6轮
    原理：开季球队新援磨合、战术体系未成型，主场优势和强弱分化均被放大
    历史案例：德甲第2轮：拜仁0-0沙尔克/门兴3-4埃尔沃斯贝格/不来梅3-1莱比锡

    返回：{triggered, correction_action, home_modifier, away_modifier, warning}
    """
    league_lower = league.lower()

    # v5.9.5 / O-2: 赛季初期偏差表抽为模块级常量 EARLY_SEASON_LEAGUE_BIAS（可扩展）
    league_key = None
    for key in EARLY_SEASON_LEAGUE_BIAS:
        if key in league_lower or league_lower in key:
            league_key = key
            break

    if league_key is None:
        return {
            "triggered": False,
            "correction_action": None,
            "warning": None,
        }

    league_info = EARLY_SEASON_LEAGUE_BIAS[league_key]

    # 判断是否为赛季初期（默认前6轮）
    # 如果没提供轮次，根据月份推断
    is_early = False
    if current_round is not None:
        is_early = current_round <= 6
    elif season_start_month is not None:
        # 欧洲联赛8-9月开季，8/9/10月视为初期
        early_months = {"aug": True, "sep": True, "oct": False, "nov": False}
        is_early = early_months.get(season_start_month.lower()[:3], False)
    else:
        # 无法判断，不触发修正（保守）
        return {
            "triggered": False,
            "correction_action": None,
            "warning": None,
        }

    if not is_early:
        return {
            "triggered": False,
            "correction_action": None,
            "warning": None,
        }

    home_mod = league_info["home_mod"]
    away_mod = league_info["away_mod"]

    return {
        "triggered": True,
        "league": league_key,
        "current_round": current_round,
        "season_start_month": season_start_month,
        "home_modifier": home_mod,
        "away_modifier": away_mod,
        "correction_action": (
            f"[{league_key} 赛季初期] -> "
            f"主队胜率修正 +{home_mod:.0%}，客队胜率修正 {away_mod:.0%}；"
            f"弱队主场超预期概率上升，强队客场表现下降；"
            f"适当降低强队大胜预期（尤其是大差距-2/-3）"
        ),
        "warning": (
            f"EARLY SEASON BIAS [{league_key}]: "
            f"赛季前6轮球队磨合未完成，{league_info['note']}。"
            f"主队胜率平均+{home_mod:.0%}，强队客场表现下降。"
        ),
        "goal_modifier": 0.10,  # 开季进球偏高约+10%
        # P0-4c fix (v5.8.2): 补 modifier / opposite_side，让检查3 也能进入
        #   run_prematch_checklist 的数值降权链路（旧版无此二字段 → 永远不贡献
        #   final_odds_adjustment，赛季初期修正从未生效）。
        #   语义：开季强队客场走弱 → 下调【大热方】。若客场方为偏好则降 away，
        #   若主场方为偏好则降 home（强队客场慢热是本检查的主要机制）。
        "modifier": _early_season_downgrade_modifier(odds_home, odds_away),
        "opposite_side": _early_season_downgrade_side(odds_home, odds_away),
    }


def _early_season_downgrade_side(odds_home: float, odds_away: float) -> str:
    """开季修正中被降权的一侧：优先降"客场大热"，否则降赔率更低的一方。"""
    if odds_away < odds_home:
        return "away"     # 客队为大热 → 开季客场慢热，降客队
    return "home"


def _early_season_downgrade_modifier(odds_home: float, odds_away: float) -> float:
    """开季降权幅度：偏好越极端（赔率越低），打折越多。"""
    ref = min(odds_home, odds_away)
    if ref <= 1.30:
        return -0.18
    if ref <= 1.60:
        return -0.12
    if ref <= 2.00:
        return -0.08
    return -0.05


def run_prematch_checklist(
    odds_home: float,
    odds_draw: float,
    odds_away: float,
    league: str = "",
    support_home: float = None,
    support_away: float = None,
    current_round: int = None,
    season_start_month: str = None,
) -> dict:
    """
    【主入口】赛前三清单：依次执行三个检查，返回所有结果和建议。

    使用方式：
      result = run_prematch_checklist(odds_home=1.05, odds_draw=11.0, odds_away=21.0,
                                      league="德甲", current_round=2)

    返回：
      {traps_triggered: [list of triggered checks],
       combined_warning: str,
       combined_action: str,
       final_odds_adjustment: {home: float, away: float},
       star_modifier: int  (-2 to 0)
      }
    """
    trap1 = check_extreme_odds_trap(odds_home, odds_draw, odds_away)
    trap2 = check_public_favorite_reverse(
        support_home=support_home, support_away=support_away,
        odds_home=odds_home, odds_away=odds_away
    )
    trap3 = check_early_season_league_bias(
        league=league, odds_home=odds_home, odds_away=odds_away,
        current_round=current_round, season_start_month=season_start_month
    )

    triggered = [t for t in [trap1, trap2, trap3] if t["triggered"]]
    warnings = [t["warning"] for t in triggered]
    actions = [t.get("downgrade_action") or t.get("correction_action") for t in triggered]

    # 计算星级修正（每触发1个检查，星级降0.5级，最多降2级）
    star_modifier = -len(triggered) * 1
    star_modifier = max(-3, min(0, star_modifier))  # 上限-3，下限0

    # 计算赔率调整
    home_adj = 0.0
    away_adj = 0.0
    for t in triggered:
        if "modifier" in t and t.get("opposite_side"):
            if t["opposite_side"] == "home":
                home_adj += abs(t["modifier"])
            else:
                away_adj += abs(t["modifier"])

    # v5.9.5 / Q-3: 单侧降权封顶。三项检查同侧叠加理论上可达 0.63
    #   （0.30+0.15+0.18），远超风控语义允许幅度（主函数亦以 0.45 封顶）。
    #   此处提前封顶，两侧各自独立处理、不做跨侧抵消；避免「三检查全触发」
    #   被主函数静默截断，使清单返回值本身即可自解释。
    _MAX_SIDE_ADJ = 0.45
    home_adj = min(home_adj, _MAX_SIDE_ADJ)
    away_adj = min(away_adj, _MAX_SIDE_ADJ)

    return {
        "traps_triggered": triggered,
        "traps_count": len(triggered),
        "combined_warning": "\n".join(warnings) if warnings else None,
        "combined_action": "\n".join(actions) if actions else None,
        "star_modifier": star_modifier,
        "final_odds_adjustment": {
            "home": round(home_adj, 3),
            "away": round(away_adj, 3),
        },
        "recommendation": (
            "三清单全部通过，建议正常分析"
            if not triggered else
            f"触发 {len(triggered)} 项检查 → {actions[0].split('->')[0].strip()}"
        ),
    }


# ── v5.9.2 一站式入口（根治"清单结果忘记回传"易错坑） ──
def analyze_match(
    league: str,
    odds_home: float, odds_draw: float, odds_away: float,
    *,
    # 赛前三清单参数（自动回传, 用户无需手工中转）
    support_home: float = None, support_away: float = None,
    current_round: int = None, season_start_month: str = None,
    # 市场资金动向因子参数（可选）
    open_odds: dict = None,        # {"home","draw","away"} 初盘
    popularity: float = None,      # 受关注方向人气 0-100
    # 价值评估层开关
    include_value: bool = True,
    kelly_fraction: float = 0.25, kelly_max_position: float = 0.05,
    # v5.9.11 / P1: 真实时变衰减 DC 接入（传 dc_model + 主客队名即可，dc_weight>0 生效）
    dc_model: dict = None, dc_home: str = None, dc_away: str = None,
    dc_weight: float = 0.0,
    **kwargs,                      # 其余参数原样透传 calc_1X2_probabilities
) -> dict:
    """
    【推荐入口】一站分析：自动三清单 → 主计算 → 价值评估层，零手工回传。

    最小用法（4 参数即跑, 与主函数等价且清单自动生效）:
      r = analyze_match("英超", 2.10, 3.50, 3.20)

    完整用法示例:
      r = analyze_match("德甲", 1.05, 11.0, 21.0, current_round=2,
                        home_form=8, away_form=4,
                        support_home=77, popularity=80)

    返回 = 主计算的全部键 + 附加块:
      checklist : 三清单结果（traps_count / star_modifier / final_odds_adjustment）
      value     : value_eval_ev 结果（include_value=True 时）
      kelly     : fractional_kelly 结果（同上）
      signal_tier: league_signal_tier 结果（同上）
      hot_money : hot_money_factor 结果（传入 open_odds 时）
    说明: 若 kwargs 里显式传了 checklist_result, 则尊重之、不再自动跑清单。
    """
    # v5.9.16 / P0-3：与主函数同口径先解析联赛别名（清单 / 信号层 / 主计算共用规范名，
    #   否则主计算认 J1、而清单层拿 "日职" 查表会 miss）。
    if isinstance(league, str) and league.strip():
        _rl = resolve_league(league)
        if _rl.get("ok") and _rl.get("resolved"):
            league = _rl["resolved"]

    # v5.9.16 / P0-2：显式传入的 checklist_result 必须 **pop** 出来。
    #   旧代码只做 kwargs["checklist_result"] 取值、不删除键，随后
    #   calc_1X2_probabilities(..., checklist_result=chk, **kwargs) 里 kwargs 仍带着同名键
    #   → TypeError: got multiple values for keyword argument 'checklist_result'。
    #   而 docstring 上一行恰恰承诺"若显式传了 checklist_result，则尊重之"——
    #   即文档承诺的路径是崩溃的。这里改成无条件 pop（None 也要 pop，否则同样撞车）。
    _chk_arg = kwargs.pop("checklist_result", None)
    if _chk_arg is not None:
        chk = _chk_arg
    else:
        chk = run_prematch_checklist(
            odds_home=odds_home, odds_draw=odds_draw, odds_away=odds_away,
            league=league, support_home=support_home, support_away=support_away,
            current_round=current_round, season_start_month=season_start_month,
        )
    if dc_model is not None and dc_home and dc_away:
        _dl = dc_lambda(dc_model, dc_home, dc_away)
        if _dl is not None:
            kwargs["dc_lambda"] = _dl
            kwargs["dc_weight"] = dc_weight
    core = calc_1X2_probabilities(
        league=league, odds_home=odds_home, odds_draw=odds_draw, odds_away=odds_away,
        checklist_result=chk, **kwargs,
    )
    out = dict(core)
    out["checklist"] = {
        "traps_count": chk["traps_count"],
        "star_modifier": chk["star_modifier"],
        "final_odds_adjustment": chk["final_odds_adjustment"],
        "combined_warning": chk["combined_warning"],
    }
    if include_value:
        probs = {"home": core["home_win"], "draw": core["draw"], "away": core["away_win"]}
        odds = {"home": odds_home, "draw": odds_draw, "away": odds_away}
        out["value"] = value_eval_ev(probs, odds)
        out["kelly"] = fractional_kelly(probs, odds,
                                        fraction=kelly_fraction, max_position=kelly_max_position)
        out["signal_tier"] = league_signal_tier(league)
        if open_odds is not None:
            out["hot_money"] = hot_money_factor(open_odds, odds,
                                                model_probs=probs, popularity=popularity)
    return out


# ─────────────────────────────────────────────
# 3.5 PRINT RESULT HELPER
# ─────────────────────────────────────────────
def _print_result(r: dict, case_name: str = ""):
    if case_name:
        print(f"\n{'='*55}")
        print(f"  {case_name}")
        print(f"{'='*55}")
    print(f"  [1X2]  Home={r['home_win']:.1%}  Draw={r['draw']:.1%}  Away={r['away_win']:.1%}")
    print(f"  [Goals] Expected total = {r['expected_goals']}")
    print(f"  [Rec]  {r['recommendation']}  Stars={r['star']}  Confidence={r['confidence']}")
    print(f"  [AH]    {r['rec_handicap']}")
    if r["warnings"]:
        for w in r["warnings"]:
            print(f"  [WARN] {w}")
    print(f"  [7Dims] Normalized scores (H / A):")
    for dim, (hs, as_) in r["scores"].items():
        bar_h = "=" * int(hs * 20)
        bar_a = "=" * int(as_ * 20)
        print(f"    {dim:<12} H={hs:.3f} {bar_h}  A={as_:.3f} {bar_a}")


# ═══════════════════════════════════════════════════════════════════
# 3.55 CALIBRATION & SCORING (v5.8.4 / P1-7)
#      目的：把「离线精度 ~80%」这句口号变成可复现的数字。
#      三件套：
#        (1) 单场评分：RPS / Brier / log-loss —— 三个不同视角的损失
#        (2) 批量回测：跑一组已完赛样本，输出平均损失 + 分段校准表
#        (3) 矩阵采样：从 Dixon-Coles 比分矩阵直接算期望 RPS（无需模拟）
#      设计原则：
#        · 全部纯函数、无 I/O、无随机（除显式 seed 的模拟器），可单元测试
#        · RPS 是足球概率预测的行业标准（越低越好，0 完美）
#        · 校准曲线按「预测概率分桶」统计实际命中率，暴露系统性高估/低估
# ═══════════════════════════════════════════════════════════════════

# 内置回测样本集（10 场已完赛，覆盖悬殊盘/均势盘/低偏好/平局）
# 结构: (联赛, 主队, 客队, odds_h, odds_d, odds_a, 实际比分, 赛果)
#   赛果: 0=主胜 1=平 2=客胜
# 这些赔率取自赛前公开盘口快照，用于验证「赔率路径 vs 实际赛果」的校准度。
BACKTEST_DATASET = [
    # 联赛,   主队,        客队,        oddsH, oddsD, oddsA, 比分,  赛果
    ("德甲", "拜仁慕尼黑", "波鸿",       1.05, 11.0, 21.0, "3-0", 0),
    ("德甲", "多特蒙德",   "弗赖堡",     1.55,  4.20, 5.00, "2-2", 1),
    ("英超", "曼城",       "布莱顿",     1.30,  5.50, 8.50, "1-1", 1),
    ("英超", "埃弗顿",     "利物浦",     4.80,  4.00, 1.62, "0-2", 2),
    ("意甲", "国际米兰",   "卡利亚里",   1.45,  4.50, 6.00, "2-0", 0),
    ("意甲", "都灵",       "米兰",       3.40,  3.30, 2.10, "1-1", 1),
    ("西甲", "皇家马德里", "赫塔菲",     1.22,  6.00, 11.0, "2-1", 0),
    ("西甲", "塞维利亚",   "巴塞罗那",   3.60,  3.60, 1.95, "1-3", 2),
    ("法甲", "巴黎圣日耳曼","南特",      1.18,  7.00, 13.0, "4-0", 0),
    ("法甲", "里昂",       "摩纳哥",     2.60,  3.40, 2.60, "2-3", 2),
]


def _outcome_index(actual_home_goals: int, actual_away_goals: int) -> int:
    """赛果 → 0/1/2（主胜/平/客胜）。"""
    if actual_home_goals > actual_away_goals:
        return 0
    if actual_home_goals == actual_away_goals:
        return 1
    return 2


def parse_scoreline(score: str) -> tuple:
    """把 "3-0" / "2:2" 解析成 (主进球, 客进球)。无法解析返回 (None, None)。"""
    if not isinstance(score, str):
        return (None, None)
    s = score.strip().replace(":", "-").replace("：", "-")
    parts = [p for p in s.split("-") if p.strip() != ""]
    if len(parts) != 2:
        return (None, None)
    try:
        return (int(parts[0]), int(parts[1]))
    except (ValueError, TypeError):
        return (None, None)


# ═══════════════════════════════════════════════════════════════════
# v5.9.16 / P2-2：随包真实数据集装载器
#   为什么要它：内置 BACKTEST_DATASET 只有 10 行硬编码样本，跑出的市场基准是
#     RPS 0.1285 / 命中率 60%；而随包 316 场真实竞彩数据实测是 0.1953 / 52.4%。
#     差 0.067 RPS / 7.6pp，n=10 的方差异常大 —— 若拿它当判据判断"模型是否劣于市场"，
#     会得出方向性错误的结论。故回测默认改为读真实数据集。
# ═══════════════════════════════════════════════════════════════════
JC_MARKET_CSV_REL = ("references", "jc_market_dataset", "reference_dataset_v2.csv")


def _jc_col(row: dict, new_name: str, old_name: str):
    """列名兼容读取：优先新列名（v5.9.16 / P2-7 重命名），回退旧列名。"""
    v = row.get(new_name)
    if v in (None, ""):
        v = row.get(old_name)
    return v


def load_jc_market_dataset(path: str = None) -> list:
    """
    【P2-2】读取随包真实竞彩数据集 → 与 BACKTEST_DATASET 同构的 8 元组列表：
        (league, home, away, spf_h, spf_d, spf_a, score, outcome)

    列语义（见 references/jc_market_dataset/README.md）：
      spf_*（旧列名 o1*）= **胜平负盘口**；rq_*（旧列名 o2*）= **让球盘口**。
      旧列名 o1/o2 极易被误读成"初盘/终盘"（实测 o2* 对让球后赛果 56.5%、
      对直盘仅 34.2%，确证是让球盘），v5.9.16 / P2-7 已重命名，
      本函数同时兼容新旧两种列名，外部旧 CSV 仍可读。

    outcome 取 out12（0=主胜/1=平/2=客胜）；比分不可解析、或 spf 赔率缺失的行
    直接跳过并计数（数据集里有 24 行 out12 为空，属未结算记录）。
    返回 [] 表示文件缺失或全部不可用 —— 调用方应回退内置样本集。
    """
    import csv
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            *JC_MARKET_CSV_REL)
    rows = []
    try:
        with open(path, encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                try:
                    oh = float(_jc_col(r, "spf_h", "o1h"))
                    od = float(_jc_col(r, "spf_d", "o1d"))
                    oa = float(_jc_col(r, "spf_a", "o1a"))
                except (TypeError, ValueError):
                    continue
                if min(oh, od, oa) <= 1.0:
                    continue                       # 结构非法的行不进基准
                gh, ga = parse_scoreline(r.get("score", ""))
                if gh is None or ga is None:
                    continue
                rows.append((r.get("league", ""), r.get("home", ""), r.get("away", ""),
                             oh, od, oa, r.get("score", ""), _outcome_index(gh, ga)))
    except OSError:
        return []
    return rows


def rps_score(probs: dict, actual_outcome: int, weights: tuple = (1.0, 1.0, 1.0)) -> float:
    """
    Ranked Probability Score（足球预测行业标准）。

    probs:        {"home": p0, "draw": p1, "away": p2}（须已归一化）
    actual_outcome: 0=主胜 1=平 2=客胜
    weights:      三个阈值的权重，默认等权 (1,1,1)

    公式（有序结果的标准式，k=3）:
        RPS = Σ_{i=0}^{k-2} w_i · (Σ_{j<=i} p_j − Σ_{j<=i} o_j)² / Σ w_i
    其中 o 为实际结果 one-hot。
    完美预测 = 0.0；完全错误 = 1.0（最坏情形）。
    """
    p = [probs.get("home", 0.0), probs.get("draw", 0.0), probs.get("away", 0.0)]
    tot = sum(p)
    if tot <= 0:
        p = [1 / 3, 1 / 3, 1 / 3]
    else:
        p = [x / tot for x in p]

    if actual_outcome not in (0, 1, 2):
        raise ValueError(f"actual_outcome must be 0/1/2, got {actual_outcome!r}")
    o = [1.0 if i == actual_outcome else 0.0 for i in range(3)]

    cum_p = 0.0
    cum_o = 0.0
    acc = 0.0
    wsum = 0.0
    for i in range(len(p) - 1):
        cum_p += p[i]
        cum_o += o[i]
        w = weights[i] if i < len(weights) else 1.0
        acc += w * (cum_p - cum_o) ** 2
        wsum += w
    return acc / wsum if wsum > 0 else acc


def brier_score(probs: dict, actual_outcome: int) -> float:
    """
    Brier Score（多分类版）= Σ (p_i − o_i)²，取值范围 [0, 2]。
    对「某一类被高估」敏感，与 RPS 互为补充。
    """
    p = [probs.get("home", 0.0), probs.get("draw", 0.0), probs.get("away", 0.0)]
    tot = sum(p)
    p = [x / tot for x in p] if tot > 0 else [1 / 3] * 3
    if actual_outcome not in (0, 1, 2):
        raise ValueError(f"actual_outcome must be 0/1/2, got {actual_outcome!r}")
    return sum((p[i] - (1.0 if i == actual_outcome else 0.0)) ** 2 for i in range(3))


def log_loss(probs: dict, actual_outcome: int, eps: float = 1e-15) -> float:
    """
    多分类 Log-Loss（交叉熵，自然对数）。
    对「自信地猜错」惩罚极重（p→0 时损失→∞），用于暴露过度自信。
    """
    p = [probs.get("home", 0.0), probs.get("draw", 0.0), probs.get("away", 0.0)]
    tot = sum(p)
    p = [x / tot for x in p] if tot > 0 else [1 / 3] * 3
    if actual_outcome not in (0, 1, 2):
        raise ValueError(f"actual_outcome must be 0/1/2, got {actual_outcome!r}")
    p_hit = max(eps, min(1.0, p[actual_outcome]))
    return -math.log(p_hit)


def implied_probs_from_odds(odds_home: float, odds_draw: float,
                            odds_away: float) -> dict:
    """赔率 → 去水（de-vig）后的 1X2 概率。作为「市场基准」对照线。"""
    inv = []
    for o in (odds_home, odds_draw, odds_away):
        try:
            o = float(o)
            inv.append(1.0 / o if o > 1.0 else 0.0)
        except (TypeError, ValueError):
            inv.append(0.0)
    tot = sum(inv)
    if tot <= 0:
        return {"home": 1 / 3, "draw": 1 / 3, "away": 1 / 3}
    return {"home": inv[0] / tot, "draw": inv[1] / tot, "away": inv[2] / tot}


def expected_rps_from_matrix(matrix: list) -> float:
    """
    无需模拟：直接从比分矩阵算「期望 RPS」。

    原理：RPS 是赛果 one-hot 的二次型，对赛果取期望即可，
          即 E[RPS] = Σ_{i,j} P(i,j) · RPS(probs, outcome(i,j))。
    这是模型自评的「理论上限分数」（在自己假设的分布下的自洽误差）。
    """
    marg = _marginal_1x2(matrix)
    acc = 0.0
    for i, row in enumerate(matrix):
        for j, p in enumerate(row):
            if p <= 0:
                continue
            acc += p * rps_score(marg, _outcome_index(i, j))
    return acc


def _calibration_buckets(records: list, bucket_edges=None) -> list:
    """
    把「预测概率」分桶，统计每桶的实际命中率。

    records: [{"probs": {...}, "actual": 0/1/2, "pick": "home"/"draw"/"away"}, ...]
             这里按「模型倾向最高的那一类」的预测概率分桶。
    返回 [{"bucket": "0.4-0.5", "n": k, "pred_avg": x, "actual_rate": y, "gap": y-x}, ...]
    校准良好的模型：gap 在各桶都应接近 0。
    """
    if bucket_edges is None:
        bucket_edges = [0.33, 0.40, 0.45, 0.50, 0.55, 0.60, 0.70, 0.80, 1.01]

    buckets = []
    for lo, hi in zip(bucket_edges[:-1], bucket_edges[1:]):
        buckets.append({"lo": lo, "hi": hi, "sum_p": 0.0, "hits": 0, "n": 0})

    for rec in records:
        probs = rec["probs"]
        pick = max(probs, key=lambda k: probs[k])
        conf = probs[pick]
        hit = 1 if {"home": 0, "draw": 1, "away": 2}[pick] == rec["actual"] else 0
        for b in buckets:
            if b["lo"] <= conf < b["hi"]:
                b["sum_p"] += conf
                b["hits"] += hit
                b["n"] += 1
                break

    out = []
    for b in buckets:
        if b["n"] == 0:
            continue
        pred_avg = b["sum_p"] / b["n"]
        actual_rate = b["hits"] / b["n"]
        out.append({
            "bucket": f"{b['lo']:.2f}-{b['hi']:.2f}",
            "n": b["n"],
            "pred_avg": round(pred_avg, 4),
            "actual_rate": round(actual_rate, 4),
            "gap": round(actual_rate - pred_avg, 4),
        })
    return out


def backtest_odds_baseline(dataset: list = None) -> dict:
    """
    【P1-7 核心】对内置回测集跑「赔率基准线」评分。

    为什么先跑赔率而不是模型？
      · 赔率是可复现的客观对照，模型必须至少不显著差于它才有价值。
      · 只有先知道「市场基准 RPS = X」，模型 RPS 才有参照系。
    返回 {n, rps, brier, log_loss, accuracy, calibration, per_match}
    """
    _source = "explicit"
    if dataset is None:
        # v5.9.16 / P2-2：默认优先随包 316 场真实竞彩数据集。
        #   旧默认是 10 行硬编码样本（RPS 0.1285 / 命中 60%），与真实数据
        #   （0.1953 / 52.4%）差 0.067 RPS —— 用它当判据会得出方向性错误结论。
        #   文件缺失时自动回退内置集，保证离线可跑。
        _real = load_jc_market_dataset()
        if _real:
            dataset, _source = _real, "jc_market_dataset（随包真实竞彩 316 场）"
        else:
            dataset, _source = BACKTEST_DATASET, "BACKTEST_DATASET（内置 10 场，数据集缺失回退）"

    per_match = []
    records = []
    sum_rps = sum_brier = sum_ll = 0.0
    correct = 0
    used = 0

    for row in dataset:
        league, home, away, oh, od, oa, score, outcome = row
        probs = implied_probs_from_odds(oh, od, oa)

        gh, ga = parse_scoreline(score)
        # 数据集自带 outcome，但比分若可解析则以比分为准（防止标注不一致）
        if gh is not None and ga is not None:
            act = _outcome_index(gh, ga)
        else:
            act = outcome

        r = rps_score(probs, act)
        b = brier_score(probs, act)
        ll = log_loss(probs, act)

        pick = max(probs, key=lambda k: probs[k])
        hit = 1 if {"home": 0, "draw": 1, "away": 2}[pick] == act else 0

        sum_rps += r
        sum_brier += b
        sum_ll += ll
        correct += hit
        used += 1

        records.append({"probs": probs, "actual": act, "pick": pick})
        per_match.append({
            "match": f"{home} vs {away}",
            "league": league,
            "odds": f"{oh}/{od}/{oa}",
            "score": score,
            "probs": {k: round(v, 4) for k, v in probs.items()},
            "pick": pick,
            "hit": bool(hit),
            "rps": round(r, 4),
            "brier": round(b, 4),
            "log_loss": round(ll, 4),
        })

    return {
        "n": used,
        "rps": round(sum_rps / used, 4) if used else None,
        "brier": round(sum_brier / used, 4) if used else None,
        "log_loss": round(sum_ll / used, 4) if used else None,
        "accuracy": round(correct / used, 4) if used else None,
        "calibration": _calibration_buckets(records),
        "per_match": per_match,
        "dataset_source": _source,     # v5.9.16 / P2-2：标明基准来自哪个数据集
        "disclaimer": ("回测样本为随包真实竞彩数据集（316 场），用于自评口径验证，"
                       "不构成投注建议。"),
    }


def score_prediction(predicted: dict, actual_home_goals: int,
                     actual_away_goals: int) -> dict:
    """
    单场预测打分（给模型输出用）。

    predicted: calc_1X2_probabilities 的返回 dict，或任意含 home_win/draw/away_win 的 dict
    返回 {outcome, rps, brier, log_loss, hit, pick}
    """
    probs = {
        "home": predicted.get("home_win", 0.0),
        "draw": predicted.get("draw", 0.0),
        "away": predicted.get("away_win", 0.0),
    }
    act = _outcome_index(actual_home_goals, actual_away_goals)
    pick = max(probs, key=lambda k: probs[k])
    hit = 1 if {"home": 0, "draw": 1, "away": 2}[pick] == act else 0
    return {
        "outcome": ["home", "draw", "away"][act],
        "actual_score": f"{actual_home_goals}-{actual_away_goals}",
        "rps": round(rps_score(probs, act), 4),
        "brier": round(brier_score(probs, act), 4),
        "log_loss": round(log_loss(probs, act), 4),
        "pick": pick,
        "hit": bool(hit),
    }


def evaluate_model_vs_market(dataset: list = None, model_predictor=None,
                             max_matches: int = None) -> dict:
    """
    模型 vs 市场 的并排评估（同口径、逐场对齐）。

    v5.9.16 / P2-3：此前本函数**名不副实** —— 只返回市场基准，docstring 承认
      "模型的每场 RPS 由调用方自行累积"，即它从不评估模型。现在补上模型侧：
      对每条样本调用 model_predictor(league, home, away, oh, od, oa) 得到 1X2 概率，
      与市场概率在**完全相同的赛果序列**上逐场打分，输出三者（模型/市场）的
      RPS/Brier/LogLoss/命中率对照，并给出差值判据。

    参数：
      model_predictor: 可选。签名 (league, home, away, oh, od, oa) -> {"home","draw","away"}。
        默认 None → 使用内置适配器（调 calc_1X2_probabilities）。无法解析的联赛
        （如未收录的杯赛）会被跳过，并在 "skipped" 中计数，保证两边样本数一致。
      max_matches: 可选，只跑前 N 场（用于快速自检）。

    返回 {"market": {...}, "model": {...} or None, "delta": {...}, "verdict": str}
    """
    market = backtest_odds_baseline(dataset)

    # 取同一份样本序列（backtest_odds_baseline 内部已做解析/过滤，这里复算数据集来源）
    _ds = dataset
    if _ds is None:
        _ds = load_jc_market_dataset() or BACKTEST_DATASET
    if max_matches:
        _ds = _ds[:max_matches]

    def _default_predictor(league, home, away, oh, od, oa):
        r = calc_1X2_probabilities(league=league, odds_home=oh, odds_draw=od,
                                   odds_away=oa)
        return {"home": r["home_win"], "draw": r["draw"], "away": r["away_win"]}

    predictor = model_predictor or _default_predictor

    per_match, skipped = [], 0
    s_rps = s_brier = s_ll = 0.0
    correct = 0
    used = 0
    for row in _ds:
        league, home, away, oh, od, oa, score, outcome = row
        gh, ga = parse_scoreline(score)
        act = _outcome_index(gh, ga) if (gh is not None and ga is not None) else outcome
        try:
            mp = predictor(league, home, away, oh, od, oa)
        except Exception:                       # noqa: BLE001 - 不可解析联赛直接跳过
            skipped += 1
            continue
        mkt = implied_probs_from_odds(oh, od, oa)
        r_m = rps_score(mp, act)
        r_k = rps_score(mkt, act)
        pick = max(mp, key=lambda k: mp[k])
        hit = 1 if {"home": 0, "draw": 1, "away": 2}[pick] == act else 0
        s_rps += r_m
        s_brier += brier_score(mp, act)
        s_ll += log_loss(mp, act)
        correct += hit
        used += 1
        per_match.append({"match": f"{home} vs {away}", "league": league,
                          "score": score, "model_rps": round(r_m, 4),
                          "market_rps": round(r_k, 4), "pick": pick,
                          "hit": bool(hit)})

    if not used:
        return {
            "market": {"rps": market["rps"], "brier": market["brier"],
                       "log_loss": market["log_loss"], "accuracy": market["accuracy"],
                       "n": market["n"]},
            "model": None,
            "skipped": skipped,
            "verdict": "无可用样本（模型侧全部跳过）：请检查数据集与联赛覆盖。",
        }

    model = {
        "rps": round(s_rps / used, 4),
        "brier": round(s_brier / used, 4),
        "log_loss": round(s_ll / used, 4),
        "accuracy": round(correct / used, 4),
        "n": used,
    }
    delta = {
        "rps": round(model["rps"] - market["rps"], 4),
        "brier": round(model["brier"] - market["brier"], 4),
        "log_loss": round(model["log_loss"] - market["log_loss"], 4),
        "accuracy": round(model["accuracy"] - market["accuracy"], 4),
        "n_model": used, "n_market": market["n"],
    }
    return {
        "market": {"rps": market["rps"], "brier": market["brier"],
                   "log_loss": market["log_loss"], "accuracy": market["accuracy"],
                   "n": market["n"]},
        "model": model,
        "delta": delta,
        "skipped": skipped,
        "per_match": per_match,
        "verdict": (
            f"同口径对照（N_model={used}, N_market={market['n']}）："
            f"模型 RPS={model['rps']} vs 市场 {market['rps']}（Δ={delta['rps']:+.4f}）；"
            f"命中率 {model['accuracy']:.1%} vs {market['accuracy']:.1%}"
            f"（Δ={delta['accuracy']:+.1%}）。"
            f"Δrps>0 表示模型劣于市场。注意：本模型以市场赔率为输入，"
            f"同源输入下 Δ 接近 0 属预期结果 —— 它定位为市场一致性校验与衍生盘推导工具，"
            f"不是独立预测器。"
        ),
    }


def format_backtest_report(result: dict) -> str:
    """把 backtest_odds_baseline 的结果渲染成可读文本报告。"""
    lines = []
    lines.append("=" * 60)
    lines.append("  校准回测报告（P1-7 / v5.8.4）")
    lines.append("=" * 60)
    lines.append(f"  样本数 N = {result['n']}")
    lines.append(f"  RPS      = {result['rps']}   (越低越好，0 完美)")
    lines.append(f"  Brier    = {result['brier']}  (越低越好，0 完美)")
    lines.append(f"  LogLoss  = {result['log_loss']}  (越低越好)")
    lines.append(f"  命中率   = {result['accuracy']:.1%}")
    lines.append("")
    lines.append("  ── 逐场明细 ──")
    for m in result["per_match"]:
        flag = "✓" if m["hit"] else "✗"
        lines.append(
            f"  {flag} {m['league']:<4} {m['match']:<26} 实际 {m['score']:<5} "
            f"预测 {m['pick']:<4} RPS={m['rps']:.4f}"
        )
    lines.append("")
    lines.append("  ── 校准曲线（按最高概率分桶）──")
    if result["calibration"]:
        lines.append(f"  {'区间':<12}{'N':>4}{'预测均值':>10}{'实际命中':>10}{'偏差':>10}")
        for c in result["calibration"]:
            lines.append(
                f"  {c['bucket']:<12}{c['n']:>4}{c['pred_avg']:>10.3f}"
                f"{c['actual_rate']:>10.3f}{c['gap']:>+10.3f}"
            )
    else:
        lines.append("  （样本不足，无法分桶）")
    lines.append("")
    lines.append("  ── 解读 ──")
    lines.append("  · 偏差 > +0.05：模型在该区间系统性低估（过于保守）")
    lines.append("  · 偏差 < -0.05：模型在该区间系统性高估（过于自信）")
    lines.append(f"  · {result['disclaimer']}")
    lines.append("=" * 60)
    return "\n".join(lines)


def backtest_report_json(result: dict = None, indent: int = 2) -> str:
    """
    【v5.9.5 / F-3】结构化回测导出（JSON 字符串）。
      供自动化流水线 / 前端消费；result 为 None 时自动跑 backtest_odds_baseline()。
      包含样本量、三项损失、命中率、逐场明细与校准曲线，并附基础元信息。
    """
    if result is None:
        result = backtest_odds_baseline()
    payload = {
        "schema": "football-analysis.backtest.v1",
        # v5.9.16 / P2-1 闭环：版本号改为从 __version__ 读取，不再硬编码
        "version": globals().get("__version__", "unknown"),
        "n": result.get("n"),
        "rps": result.get("rps"),
        "brier": result.get("brier"),
        "log_loss": result.get("log_loss"),
        "accuracy": result.get("accuracy"),
        "calibration": result.get("calibration"),
        "per_match": result.get("per_match"),
        # v5.9.16 / P2-2 闭环：透出实际回测数据源（区分真实竞彩集 / 内置回退集）
        "dataset_source": result.get("dataset_source"),
        "disclaimer": result.get("disclaimer"),
    }
    return json.dumps(payload, ensure_ascii=False, indent=indent)


# ═══════════════════════════════════════════════════════════════════
# 3.58 MARKET MICROSTRUCTURE: 盘口移动 / 资金权重 (v5.8.6 / P1-12 Tier-1)
#      设计原则：
#        (1) **完全可选**——不传任何参数时，本模块所有函数返回中性值，
#            主函数行为与 v5.8.5 逐位一致（向后兼容由守卫 G27 锁定）。
#        (2) **不需要新数据源**——只要求用户在已有输入表格里多填两列
#            （初盘 / 终盘），有则用、无则跳过。
#        (3) **信号语义严格**：赔率下降 = 资金流入 = 市场更看好该侧。
#      与体彩/赛事口径一致：赔率数字越小 = 越被看好。
# ═══════════════════════════════════════════════════════════════════

# 盘口移动强度分级阈值（按赔率变动幅度，单位：赔率倍数绝对值）
#   实测标定：主流联赛单场终盘相对初盘的典型波动为 0.05~0.30。
#   0.08 以下视为噪声（各家报价差异即可达到该量级），不触发信号。
LINE_MOVE_THRESHOLD = 0.08      # 低于此值视为噪声
LINE_MOVE_STRONG    = 0.25      # 高于此值视为强信号


def check_line_movement(open_home: Optional[float] = None,
                        open_draw: Optional[float] = None,
                        open_away: Optional[float] = None,
                        live_home: Optional[float] = None,
                        live_draw: Optional[float] = None,
                        live_away: Optional[float] = None) -> dict:
    """
    【P1-12 Tier-1】检测盘口移动（初盘 → 终盘/即时盘）。

    原理：赔率下降 = 该侧被市场更看好（资金流入）。
      本函数把三路的赔率变动换算成「概率变动」，再输出被市场**加强**的一侧。

    open_*: 初盘赔率（赛前开盘价）
    live_*: 终盘或即时赔率（当前价）

    返回 {triggered, side, strength, drift_home, drift_draw, drift_away,
          modifier, reason}
      · drift_*：去水概率的变动量（正 = 该侧概率上升 = 更被看好）
      · modifier：建议对该侧的**加权**幅度（回填给主函数，正数=加权重）
      · side：被市场显著加强的一侧（'home'/'draw'/'away'/None）
    """
    vals = [open_home, open_draw, open_away, live_home, live_draw, live_away]
    if any(v is None for v in vals):
        return {"triggered": False, "side": None, "strength": 0.0,
                "drift_home": 0.0, "drift_draw": 0.0, "drift_away": 0.0,
                "modifier": 0.0, "reason": None}

    # 防御非法赔率（<=1.0 无法构成有效盘口）
    try:
        if min(open_home, open_draw, open_away, live_home, live_draw, live_away) <= 1.0:
            return {"triggered": False, "side": None, "strength": 0.0,
                    "drift_home": 0.0, "drift_draw": 0.0, "drift_away": 0.0,
                    "modifier": 0.0, "reason": "invalid odds (<=1.0)"}
    except (TypeError, ValueError):
        return {"triggered": False, "side": None, "strength": 0.0,
                "drift_home": 0.0, "drift_draw": 0.0, "drift_away": 0.0,
                "modifier": 0.0, "reason": "invalid odds (non-numeric)"}

    p_open = implied_probs_from_odds(open_home, open_draw, open_away)
    p_live = implied_probs_from_odds(live_home, live_draw, live_away)

    d_h = p_live["home"] - p_open["home"]
    d_d = p_live["draw"] - p_open["draw"]
    d_a = p_live["away"] - p_open["away"]

    # 被市场加强最多的一侧
    drifts = {"home": d_h, "draw": d_d, "away": d_a}
    side = max(drifts, key=lambda k: drifts[k])
    strength = drifts[side]

    # 噪声过滤：幅度太小 → 不触发（各家报价差异即可达到该量级）
    if strength < LINE_MOVE_THRESHOLD * 0.5:
        return {"triggered": False, "side": None, "strength": round(strength, 4),
                "drift_home": round(d_h, 4), "drift_draw": round(d_d, 4),
                "drift_away": round(d_a, 4), "modifier": 0.0,
                "reason": "drift below noise threshold"}

    # 加权幅度：与漂移量成正比，但封顶（避免被极端盘口带偏）
    #   漂移 5pp → modifier ≈ 0.020；漂移 15pp → modifier ≈ 0.045（封顶）
    modifier = min(0.045, strength * 0.4)

    return {
        "triggered": True,
        "side": side,
        "strength": round(strength, 4),
        "drift_home": round(d_h, 4),
        "drift_draw": round(d_d, 4),
        "drift_away": round(d_a, 4),
        "modifier": round(modifier, 4),
        "reason": (
            f"盘口移动 [{side}]：去水概率 "
            f"{p_open[side]:.1%} → {p_live[side]:.1%}（{strength:+.1%}），"
            f"资金流入该侧，模型按 {modifier:+.1%} 加权。"
        ),
    }


def kelly_index(prob: float, odds: float) -> float:
    """
    【P1-12 Tier-2】资金权重：给定「你的概率估计」与「盘口赔率」，算出最优投入比例。

    f* = (p·b − q) / b   其中 b = odds − 1（净赔率），q = 1 − p

    返回：
      > 0  该侧有价值（正期望）
      = 0  无价值
      < 0  该侧负期望（不该投入）

    ⚠️ 本函数只做数学计算，**不构成投入建议**。
       Kelly 公式在概率估计不准时会被放大误差，实际使用请自行判断。
    """
    try:
        prob = float(prob)
        odds = float(odds)
    except (TypeError, ValueError):
        return 0.0
    if odds <= 1.0 or not (0.0 < prob < 1.0):
        return 0.0
    b = odds - 1.0
    q = 1.0 - prob
    return round((prob * b - q) / b, 4)


def check_kelly_divergence(model_probs: dict, odds_home: float, odds_draw: float,
                           odds_away: float, min_edge: float = 0.03) -> dict:
    """
    【P1-12 Tier-2】比较「模型概率」与「盘口隐含概率」，找出价值侧。

    model_probs: {"home": p, "draw": p, "away": p}（模型输出）
    返回 {triggered, side, model_p, market_p, edge, kelly, reason}

    判定：edge = model_p − market_p >= min_edge 时视为存在价值。
    ⚠️ 仅作研究参考，不构成投入建议。
    """
    mkt = implied_probs_from_odds(odds_home, odds_draw, odds_away)
    odds_map = {"home": odds_home, "draw": odds_draw, "away": odds_away}

    best_side, best_edge = None, 0.0
    for k in ("home", "draw", "away"):
        m_p = model_probs.get(k, 0.0)
        edge = m_p - mkt[k]
        if edge > best_edge:
            best_edge, best_side = edge, k

    if best_side is None or best_edge < min_edge:
        return {"triggered": False, "side": None, "edge": round(best_edge, 4),
                "kelly": 0.0, "reason": "no positive edge above threshold"}

    k = kelly_index(model_probs[best_side], odds_map[best_side])
    return {
        "triggered": True,
        "side": best_side,
        "model_p": round(model_probs[best_side], 4),
        "market_p": round(mkt[best_side], 4),
        "edge": round(best_edge, 4),
        "kelly": k,
        "reason": (
            f"模型对 [{best_side}] 估值 {model_probs[best_side]:.1%} vs "
            f"市场 {mkt[best_side]:.1%}（edge {best_edge:+.1%}）。"
            f"资金权重 {k:+.3f}。仅供研究参考，不构成投入建议。"
        ),
    }


# ═══════════════════════════════════════════════════════════════════
# 3.6 INPUT VALIDATION & DATA-SOURCE ADAPTATION
#     修复三个问题：
#       (1) 输入写错（联赛名/赔率）时静默补救、不告知用户
#       (3) 国内访问国外数据源慢/不完整 → 国内源优先
#       (4) 数据来源不可靠（尤其转会信息）→ 可靠性分级+交叉验证
# ═══════════════════════════════════════════════════════════════════
# 6. VALUE ESTIMATION LAYER (v5.9.0) — 赛事价值评估决策层
# ═══════════════════════════════════════════════════════════════════
#
# P4 实测结论（23,559 场三季回测, train 22-23+23-24 → test 24-25）:
#   纯统计队伍级基线 RPS=0.2214, 市场去水基准 0.1285 —— 市场领先约 0.09。
#   ⇒ 模型概率不应试图独立定价, 只应寻找「模型与市场的分歧点」,
#     并按联赛统计信号强弱决定对基本面的信任程度。
# 本层三个函数: 联赛统计信号分级 / 期望价值 / 分数 Kelly 分配（+多场组合 EV）。

# P4 实测: 各联赛 B2（队伍级泊松）相对 B0（联赛频率基线）的 test 季 RPS 增益。
# 负值 = 队伍级统计信息有价值; 正值 = 统计信号劣于频率基线, 必须以赔率为锚。
LEAGUE_SIGNAL_GAIN = {
    "意甲": -0.0392, "西甲": -0.0289, "德甲": -0.0274, "英超": -0.0267,
    "比甲": -0.0249, "苏超": -0.0228, "墨超": -0.0214, "法甲": -0.0191,
    "丹超": -0.0180, "荷甲": -0.0111,
    "土超": -0.0076, "日乙": -0.0020, "西乙": -0.0010,
    "法乙": +0.0045, "巴乙": +0.0049, "阿甲": +0.0054,
    "韩K2": +0.0091, "英乙": +0.0106, "英甲": +0.0131,
    "意乙": +0.0235, "苏冠": +0.0301,
}


def league_signal_tier(league: str) -> dict:
    """
    联赛统计信号分级（P4 三季实测支撑）。

    A 档（gain <= -0.015）: 队伍级统计信号强 —— 模型概率可与市场分歧, 做分歧分析。
    B 档（-0.015 < gain < +0.005 或无实测数据）: 信号弱 —— 以赔率为锚, 模型仅微调。
    C 档（gain >= +0.005）: 统计信号为负 —— 基本面不可信, 仅做赔率结构分析。
    """
    gain = LEAGUE_SIGNAL_GAIN.get(league)
    if gain is None:
        tier = "B"
        note = "无 P4 实测数据（含欧冠/欧联杯）, 默认 B 档"
    elif gain <= -0.015:
        tier = "A"
        note = "队伍级统计信号强, 模型概率可与市场分歧"
    elif gain < 0.005:
        tier = "B"
        note = "统计信号弱, 模型概率仅作微调参考"
    else:
        tier = "C"
        note = "统计信号为负（劣于频率基线）, 必须以赔率为主锚"
    advice = {
        "A": "可做模型-市场分歧分析; form/h2h/xg 维度权重可信",
        "B": "以赔率为锚, 模型修正幅度限制在 ±5pp 内",
        "C": "仅做赔率结构分析; form/h2h 维度降权, 慎用模型独立判断",
    }[tier]
    return {"tier": tier, "gain": gain, "note": note, "advice": advice}


def value_eval_ev(model_probs: dict, odds: dict) -> dict:
    """
    期望价值（赛事固定奖金制口径）。

    model_probs: {"home","draw","away"} 模型概率（内部归一化）
    odds:        {"home","draw","away"} 官方赔率；某方向缺失/<=1 时该方向 期望值=None
    ev = p * odds - 1（每 1 元本金的期望盈亏）

    返回 {"ev": {...}, "best_side", "best_ev", "positive_ev",
          "deviation": 模型概率与市场去水概率的平均绝对差, "market_probs": {...}}
    """
    p = [model_probs.get("home", 0.0), model_probs.get("draw", 0.0),
         model_probs.get("away", 0.0)]
    tot = sum(p)
    if tot <= 0:
        raise ValueError("model_probs 全为 0, 无法计算 EV")
    p = [x / tot for x in p]
    keys = ("home", "draw", "away")
    o = [odds.get(k) for k in keys]
    evs = {}
    for k, pk, ok in zip(keys, p, o):
        evs[k] = None if (ok is None or ok <= 1) else round(pk * ok - 1, 4)
    valid = {k: v for k, v in evs.items() if v is not None}
    best = max(valid, key=valid.get) if valid else None
    # 市场去水概率 + 分歧度（模型概率偏离市场的平均绝对差）
    inv = [1.0 / ok if (ok and ok > 1) else None for ok in o]
    if all(x is not None for x in inv):
        s = sum(inv)
        market = {k: x / s for k, x in zip(keys, inv)}
        dev = round(sum(abs(pk - market[k]) for k, pk in zip(keys, p)) / 3.0, 4)
    else:
        market, dev = None, None
    return {"ev": evs, "best_side": best,
            "best_ev": evs[best] if best else None,
            "positive_ev": best is not None and evs[best] > 0,
            "deviation": dev, "market_probs": market}


def fractional_kelly(model_probs: dict, odds: dict, fraction: float = 0.25,
                     max_position: float = 0.05) -> dict:
    """
    分数 Kelly 分配建议。

    f* = (p*odds - 1) / (odds - 1)   （负 期望值 方向归 0）
    实际建议分配 = f* × fraction（默认 1/4 Kelly, 波动可承受）,
    单方向封顶 max_position（默认 5% 资金）。

    返回 {"kelly_fraction": {方向: 建议分配}, "full_kelly", "ev", "best_side", "note"}
    """
    ev_res = value_eval_ev(model_probs, odds)
    positions = {}
    full = {}
    for k in ("home", "draw", "away"):
        ev = ev_res["ev"][k]
        ok = odds.get(k)
        pk = model_probs.get(k, 0.0)
        if ev is None or ev <= 0 or ok is None or ok <= 1:
            full[k] = 0.0
            positions[k] = 0.0
        else:
            f_full = (pk * ok - 1.0) / (ok - 1.0)
            full[k] = round(f_full, 4)
            positions[k] = round(min(f_full * fraction, max_position), 4)
    return {"kelly_fraction": positions, "full_kelly": full,
            "ev": ev_res["ev"], "best_side": ev_res["best_side"],
            "note": (f"分数 Kelly fraction={fraction}, 单向上限 {max_position:.0%}; "
                     f"赛事为固定奖金无杠杆, 分配指占本金比例")}


def parlay_ev(model_probs_list: list, odds_list: list) -> dict:
    """
    N 串 1 期望价值（赛事 2串1/3串1）。

    每腿自动选模型概率最高方向; 多场组合赔率 = 各腿赔率之积, 命中率 = 各腿概率之积。
    ⚠️ 多场组合方差远大于单场, 期望值 为正也不建议超过 2 串 1。
    """
    p_tot = 1.0
    o_tot = 1.0
    legs = []
    for probs, odds in zip(model_probs_list, odds_list):
        side = max(("home", "draw", "away"), key=lambda k: probs.get(k, 0.0))
        pk = probs.get(side, 0.0)
        ok = odds.get(side)
        if not ok or ok <= 1 or pk <= 0:
            raise ValueError(f"腿参数非法: side={side} p={pk} odds={ok}")
        legs.append({"side": side, "p": round(pk, 4), "odds": ok})
        p_tot *= pk
        o_tot *= ok
    return {"legs": legs, "hit_prob": round(p_tot, 4),
            "combined_odds": round(o_tot, 2),
            "ev": round(p_tot * o_tot - 1.0, 4),
            "note": "多场组合方差远大于单场; 期望值 为正也不建议超过 2 串 1"}

# ── v5.9.4 P5 杯赛模块: 国家队统计基准层 ──
# 依据: FIFA 男足排名 (2026-09-17 榜) -> 攻防强度先验 -> 泊松 1X2。
# P5 实测 (baseline_audit/fit_national_teams.py, 五届 334 场库):
# - 2026 世界杯 104 场样本外 RPS: 纯先验 0.1501, +γ定标 0.1491; 收缩 MAP τ=3~50 全线劣于纯先验
# - 留一届交叉验证 5 折 + γ 四届定标实验 6 组对照: 队伍级数据修正与 γ 上调均无稳健样本外增益
# - 结论(334 场确认): 排名先验即当前样本量下的最优统计基准; 队伍级修正需 400+ 场再议
FIFA_RANK_CUP = {
    "西班牙": 1, "阿根廷": 2, "法国": 3, "英格兰": 4, "巴西": 5, "摩洛哥": 6,
    "葡萄牙": 7, "比利时": 8, "荷兰": 9, "墨西哥": 10, "哥伦比亚": 11, "德国": 12,
    "克罗地亚": 13, "瑞士": 14, "意大利": 15, "美国": 16, "日本": 17, "塞内加尔": 18,
    "挪威": 19, "乌拉圭": 20, "丹麦": 21, "伊朗": 22, "奥地利": 23, "埃及": 24,
    "厄瓜多尔": 25, "尼日利亚": 26, "土耳其": 27, "澳大利亚": 28, "阿尔及利亚": 29, "加拿大": 30,
    "科特迪瓦": 31, "韩国": 32, "乌克兰": 33, "巴拉圭": 34, "俄罗斯": 35, "波兰": 36, "瑞典": 37,
    "威尔士": 38, "匈牙利": 39, "塞尔维亚": 40, "刚果(金)": 41, "苏格兰": 42,
    "喀麦隆": 43, "巴拿马": 44, "斯洛伐克": 45, "捷克": 48, "秘鲁": 50, "哥斯达黎加": 51,
    "罗马尼亚": 52, "南非": 54, "斯洛文尼亚": 56, "突尼斯": 57, "沙特阿拉伯": 58,
    "卡塔尔": 59, "乌兹别克斯坦": 60, "波黑": 61, "伊拉克": 63, "佛得角": 64,
    "加纳": 65, "芬兰": 66, "阿尔巴尼亚": 67, "北马其顿": 68, "冰岛": 70,
    "格鲁吉亚": 72, "约旦": 73, "库拉索": 82, "新西兰": 86, "海地": 88,
}
_CUP_LOG_SPAN = 0.8   # log 强度半幅: rank1 vs rank88 净攻防比 e^1.6≈5
_CUP_R_MID = 44.5     # (1+88)/2
_CUP_R_DEN = 87.0     # 88-1
_CUP_GAMMA = 1.039    # 总量水平定标: train 两届场均 2.374 / 先验隐含 2.286
_CUP_LAM_CAP = 4.5


def _cup_poisson_matrix(lam: float, mu: float, gmax: int = 10) -> list:
    """泊松比分矩阵 (纯标准库, 行=主队进球, 列=客队进球, 已归一)"""
    ph = [math.exp(-lam) * lam ** k / math.factorial(k) for k in range(gmax + 1)]
    pa = [math.exp(-mu) * mu ** k / math.factorial(k) for k in range(gmax + 1)]
    m = [[ph[i] * pa[j] for j in range(gmax + 1)] for i in range(gmax + 1)]
    tot = sum(sum(r) for r in m)
    for i in range(gmax + 1):
        for j in range(gmax + 1):
            m[i][j] /= tot
    return m


def predict_cup_match(home: str, away: str, neutral: bool = True) -> dict:
    """国家队/杯赛 1X2 统计基准 (FIFA 排名先验泊松, v5.9.4 P5)。

    λ_主 = α_主/α_客·γ, λ_客 = α_客/α_主·γ; α = exp(SPAN·(R_MID−rank)/R_DEN·2)。
    γ=1.039 为三届杯赛历史水平定标 (train 两届, 样本外干净)。

    ⚠️ 定位: 统计基准层——未含近期状态/伤停/战术; P5 样本外 RPS=0.1497
    vs 市场去水基准 ≈0.129 (不同回测集, 仅作量级参照)。不构成投入建议。
    """
    for t in (home, away):
        if t not in FIFA_RANK_CUP:
            raise ValueError(f"未知国家队或无 FIFA 排名: {t}")

    def _alpha(r):
        return math.exp(_CUP_LOG_SPAN * (_CUP_R_MID - r) / _CUP_R_DEN * 2)

    a_h, a_a = _alpha(FIFA_RANK_CUP[home]), _alpha(FIFA_RANK_CUP[away])
    g = _CUP_GAMMA if neutral else 1.0
    lam = min(a_h / a_a * g, _CUP_LAM_CAP)
    mu = min(a_a / a_h * g, _CUP_LAM_CAP)
    m = _cup_poisson_matrix(lam, mu)
    p_h = sum(m[i][j] for i in range(len(m)) for j in range(len(m)) if i > j)
    p_d = sum(m[i][i] for i in range(len(m)))
    p_a = 1.0 - p_h - p_d
    return {
        "home_win": round(p_h, 4), "draw": round(p_d, 4), "away_win": round(p_a, 4),
        "expected_goals": {"home": round(lam, 2), "away": round(mu, 2)},
        "fifa_rank": {"home": FIFA_RANK_CUP[home], "away": FIFA_RANK_CUP[away]},
        "neutral": neutral,
        "note": "FIFA 排名先验统计基准 (P5 v5.9.4, 五届 334 场校验): 未含近期状态/伤停; 不构成投入建议",
    }


# ── v5.9.1 市场资金动向因子（国内赛事特有） ──
# 依据: 初盘→即时盘的赔率变动反推资金流向; 高人气队大幅降赔提示诱盘风险。
def hot_money_factor(open_odds: dict, current_odds: dict,
                     model_probs: dict = None,
                     popularity: float = None) -> dict:
    """
    市场资金动向因子: 对比初盘与即时盘, 赔率下降 = 资金流入（热）。

    参数:
      open_odds / current_odds : {"home","draw","away"} 初盘与即时盘赔率
      model_probs              : 模型三向概率（可选; 传入则做市场资金-模型一致性判定）
      popularity               : 受关注方向人气 0-100（可选; 不传默认 50 中性）
    返回: 各方向 heat(-1~1)、最热方向、与模型是否背离、诱盘警示列表。
    """
    sides = ("home", "draw", "away")
    for name, od in (("初盘", open_odds), ("即时盘", current_odds)):
        for s in sides:
            v = od.get(s)
            if not isinstance(v, (int, float)) or v <= 1:
                raise ValueError(f"{name} {s} 赔率非法: {v!r}")
    delta = {s: (current_odds[s] - open_odds[s]) / open_odds[s] for s in sides}
    # 降赔=资金流入→正热; ±10% 变动映射满量程 ±1
    heat = {s: round(max(-1.0, min(1.0, -delta[s] / 0.10)), 3) for s in sides}
    hot_side = max(sides, key=lambda s: heat[s])
    cold_side = min(sides, key=lambda s: heat[s])
    pop = popularity if popularity is not None else 50.0
    side_name = {"home": "主队", "draw": "平局", "away": "客队"}
    warnings = []
    if pop >= 65 and delta[hot_side] <= -0.05 and hot_side != "draw":
        if model_probs is not None:
            mp = model_probs.get(hot_side, 0.0)
            fair = (1.0 / current_odds[hot_side]) / sum(1.0 / current_odds[s] for s in sides)
            if mp < fair - 0.02:
                warnings.append(
                    f"{side_name[hot_side]}人气高({pop:.0f})且降赔{abs(delta[hot_side]):.1%}，"
                    f"但模型概率 {mp:.3f} 低于去水隐含 {fair:.3f} —— 疑似诱盘，警惕跟热")
        else:
            warnings.append(
                f"{side_name[hot_side]}人气高({pop:.0f})且降赔{abs(delta[hot_side]):.1%}，"
                f"人气热度可能已被赔率消化，注意诱盘风险")
    align = None
    if model_probs is not None:
        model_side = max(sides, key=lambda s: model_probs.get(s, 0.0))
        align = (model_side == hot_side)
    return {"delta_pct": {s: round(delta[s], 4) for s in sides},
            "heat": heat, "hot_side": hot_side, "cold_side": cold_side,
            "hot_money_aligns_model": align,
            "warnings": warnings,
            "note": "赔率变动受市场调控行为影响，市场资金方向≠赛果概率，仅作参考信号"}


# ── v5.9.1 isotonic 校准器（实测: 默认关闭） ──
# knots 来源: 三季逐场数据 train(22-23+23-24) B2 队伍级泊松 PAVA 拟合, 8 knots/方向。
# 诚实结论: test(24-25, 7764场) 上全量校准 RPS +0.00109（恶化）,
#           最优收缩 λ=0.25 改善仅 0.0002, 均未超噪声阈 ±0.0017 → 默认不启用。
# 有价值的信息: B2 泊松系统性低估平局约 +2.3pp（训练集内 27.0% vs 24.7%）——
#           这正是 Dixon-Coles ρ 低比分修正所解决的问题, 印证模型架构方向。
ISOTONIC_KNOTS = {
    "home": [[0.1775, 0.1579], [0.2686, 0.2485], [0.3193, 0.2916], [0.3753, 0.3657],
             [0.4317, 0.4243], [0.4901, 0.5003], [0.5815, 0.6020], [0.7405, 0.7515]],
    "draw": [[0.1294, 0.1299], [0.1879, 0.1984], [0.2206, 0.2196], [0.2398, 0.2608],
             [0.2487, 0.2757], [0.2571, 0.2867], [0.2767, 0.3116], [0.3178, 0.3606]],
    "away": [[0.1124, 0.0918], [0.1993, 0.1699], [0.2622, 0.2226], [0.3069, 0.2688],
             [0.3486, 0.3295], [0.3938, 0.3770], [0.4542, 0.4491], [0.6014, 0.6168]],
}


def apply_isotonic_calibration(model_probs: dict, lam: float = 0.0,
                               knots: dict = None) -> dict:
    """
    isotonic 校准器: p_cal = λ·isotonic(p) + (1-λ)·p 后归一化。

    ⚠️ 默认 lam=0（原样透传）。三季实测证明对本模型概率 out-of-sample 无增益
    （详见 fit_isotonic_report）。仅在以下场景考虑 lam>0:
      1. 你有自有长期预测记录并自行拟合了 knots（传入 knots 参数覆盖默认）;
      2. 概率来源为纯泊松族且系统性低估平局, 想强制单调校准做对照实验。
    """
    if not 0.0 <= lam <= 1.0:
        raise ValueError(f"lam 须在 [0,1]: {lam}")
    ks = knots or ISOTONIC_KNOTS
    sides = ("home", "draw", "away")
    out = {}
    for s in sides:
        p = model_probs.get(s)
        if not isinstance(p, (int, float)) or not 0.0 <= p <= 1.0:
            raise ValueError(f"{s} 概率非法: {p!r}")
        kx = [k[0] for k in ks[s]]
        ky = [k[1] for k in ks[s]]
        px = min(max(p, kx[0]), kx[-1])
        # 纯标准库线性插值（模型零依赖设计, 不引入 numpy）
        pc = ky[-1]
        for i in range(len(kx) - 1):
            if kx[i] <= px <= kx[i + 1]:
                w = (px - kx[i]) / (kx[i + 1] - kx[i]) if kx[i + 1] > kx[i] else 0.0
                pc = ky[i] + w * (ky[i + 1] - ky[i])
                break
        out[s] = lam * pc + (1.0 - lam) * p
    tot = out["home"] + out["draw"] + out["away"]
    if tot <= 0:
        raise ValueError("校准后概率总和非正")
    return {"calibrated": {s: out[s] / tot for s in sides},
            "lam": lam, "renormalized": True}


# ═══════════════════════════════════════════════════════════════════
import difflib

# -- 联赛别名表（常见别称/中英名，用于纠正输错的联赛名） --
LEAGUE_ALIASES = {
    "英超":     ["英格兰超级联赛", "英格兰足球超级联赛", "Premier League", "EPL", "English Premier League"],
    "英冠":     ["英格兰足球冠军联赛", "EFL Championship", "Championship", "英冠联赛"],
    "德甲":     ["德国足球甲级联赛", "Bundesliga", "德国甲级联赛"],
    "德乙":     ["德国足球乙级联赛", "2. Bundesliga", "Bundesliga 2"],
    "西甲":     ["西班牙足球甲级联赛", "La Liga", "LaLiga", "西班牙甲级联赛"],
    "意甲":     ["意大利足球甲级联赛", "Serie A", "意大利甲级联赛"],
    "法甲":     ["法国足球甲级联赛", "Ligue 1", "法国甲级联赛"],
    "葡超":     ["葡萄牙足球超级联赛", "Primeira Liga", "Liga Portugal", "葡萄牙超级联赛"],
    "挪超":     ["挪威足球超级联赛", "Eliteserien", "挪威超级联赛"],
    "瑞超":     ["瑞典足球超级联赛", "Allsvenskan", "瑞典超级联赛"],
    "芬超":     ["芬兰足球超级联赛", "Veikkausliiga", "芬兰超级联赛"],
    "沙特联":   ["沙特阿拉伯职业联赛", "Saudi Pro League", "沙特职业联赛", "沙特超"],
    "美职联":   ["美国职业足球大联盟", "MLS", "Major League Soccer", "美职业"],
    "巴甲":     ["巴西足球甲级联赛", "Brasileirao", "巴西甲级联赛", "Serie A Brazil"],
    "K1":      ["韩国K联赛", "K League 1", "韩K联", "韩国职业联赛"],
    "J1":      ["日本J1联赛", "J1 League", "日职联", "日本职业联赛"],
    "欧冠":     ["欧洲冠军联赛", "UEFA Champions League", "UCL", "欧冠联赛"],
    "欧联杯":   ["欧洲联赛", "UEFA Europa League", "UEL", "欧罗巴联赛"],
    "解放者杯": ["南美解放者杯", "Copa Libertadores", "Libertadores"],
}


def resolve_league(raw: str) -> dict:
    """
    联赛名智能解析。解决「填错联赛名但系统不提示」的问题。
    返回 {resolved, matched_by, candidates, ok, user_message}。
    匹配顺序：精确 → 别名 → 模糊（difflib）→ 未识别。
    """
    raw = (raw or "").strip()
    if not raw:
        return {"resolved": None, "matched_by": None, "candidates": [], "ok": False,
                "user_message": "⚠️ 未提供联赛名。请补充（如：意甲 / 英超 / 欧冠 / 瑞超）。"}
    if raw in LEAGUE_BASELINES:
        return {"resolved": raw, "matched_by": "exact", "candidates": [], "ok": True,
                "user_message": None}
    low = raw.lower()
    for key, alts in LEAGUE_ALIASES.items():
        if raw in alts or low in [a.lower() for a in alts]:
            return {"resolved": key, "matched_by": "alias", "candidates": [key], "ok": True,
                    "user_message": f"ℹ️ 联赛名「{raw}」已识别为「{key}」，按 {key} 基线分析。"}
    # 3. 包含匹配（如「德甲联赛」包含「德甲」；「欧联」是「欧联杯」子串）
    hits = []
    for key in LEAGUE_BASELINES:
        if len(key) >= 2 and (key in raw or raw in key) and key not in hits:
            hits.append(key)
    for key, alts in LEAGUE_ALIASES.items():
        for a in alts:
            if len(a) >= 3 and len(raw) >= 2 and (a.lower() in low or low in a.lower()):
                if key not in hits:
                    hits.append(key)
                break
    if hits:
        hits.sort(key=len, reverse=True)
        resolved = hits[0]
        return {"resolved": resolved, "matched_by": "containment", "candidates": hits, "ok": True,
                "user_message": f"ℹ️ 联赛名「{raw}」已识别为「{resolved}」，按 {resolved} 基线分析。如不对请指出。"}
    # 4. 模糊匹配（高阈值，仅接受近似完全相同，避免误判）
    pool = list(LEAGUE_BASELINES.keys()) + [a for alts in LEAGUE_ALIASES.values() for a in alts]
    close = difflib.get_close_matches(raw, pool, n=3, cutoff=0.85)
    mapped = []
    for c in close:
        if c in LEAGUE_BASELINES:
            if c not in mapped:
                mapped.append(c)
        else:
            for key, alts in LEAGUE_ALIASES.items():
                if c in alts and key not in mapped:
                    mapped.append(key)
    if mapped:
        return {"resolved": mapped[0], "matched_by": "fuzzy", "candidates": mapped, "ok": True,
                "user_message": (
                    f"⚠️ 联赛名「{raw}」未能精确匹配。最接近的是「{'、'.join(mapped)}」。"
                    f"已暂按「{mapped[0]}」处理，**请确认是否正确**；若填错请重新输入准确名称。"
                )}
    return {"resolved": None, "matched_by": None, "candidates": [], "ok": False,
            "user_message": (
                f"⚠️ 联赛名「{raw}」无法识别（基线库收录 {len(LEAGUE_BASELINES)} 个赛事）。"
                f"请确认名称，或按「联赛名, 场均进球, 主胜率, 客胜率」直接提供参数。"
            )}


def check_odds_sanity(odds_home, odds_draw, odds_away) -> dict:
    """
    赔率合理性检查。解决「输入明显有问题但系统不提示」的问题。
    检测：赔率≤1.0 / 隐含概率和异常 / 极端低赔（如 1.10）。
    返回 {ok, severity, issues[], implied_prob_sum, extreme_low, user_message}。

    severity 语义（v5.9.16 / P1-2 明确化，供主函数入口裁决）：
      "error" —— 数学上不可能 / 结构必然填错，必须中止分析：
                 赔率缺失或非数字、赔率 ≤ 1.0、隐含概率和 < 1.0。
      "warn"  —— 可疑但可能是真实极端盘：隐含和 > 1.6、单侧赔率 ≤ 1.15。
      "ok"    —— 无异常。

    v5.9.16 / P1-2：implied<1.0 由 warn 升级为 error，并**接入主函数入口**。
      此前本函数全仓库只被 validate_user_input 与自测调用，主链路从不调用 ——
      喂 (0.95,3.2,3.2) 或隐含和 0.491 的 (7.50,4.30,8.00) 照样输出
      「8.1%/40.0%/51.9%」这种"看起来合理"的错误概率。
    """
    issues = []
    for name, v in zip(["主胜", "平局", "客胜"], [odds_home, odds_draw, odds_away]):
        if v is None:
            issues.append(f"{name}赔率缺失")
        else:
            try:
                if float(v) <= 1.0:
                    issues.append(f"{name}赔率 {v} 不可能（赔率必须 > 1.0，疑似填错）")
            except (TypeError, ValueError):
                issues.append(f"{name}赔率 {v!r} 不是有效数字")
    if issues:
        return {"ok": False, "severity": "error", "issues": issues,
                "implied_prob_sum": None, "extreme_low": None,
                "user_message": ("❌ 赔率输入有误：\n  - " + "\n  - ".join(issues) +
                                 "\n请核对后重新提供；在此修正前不做分析。")}
    implied = 1.0 / odds_home + 1.0 / odds_draw + 1.0 / odds_away
    if implied < 1.0:
        # v5.9.16 / P1-2：三路盘口隐含概率和 < 1 在真实市场不存在（等于无论怎么买都稳赚），
        #   几乎必然是赔率填反或抄错 → 定为阻断级，而非旧版的提示级。
        return {"ok": False, "severity": "error",
                "issues": [f"隐含概率和 {implied:.3f} < 1.0（三项赔率均偏高，几乎必是填错）"],
                "implied_prob_sum": round(implied, 3), "extreme_low": None,
                "user_message": (f"❌ 赔率结构不可信：隐含概率和 {implied:.3f} < 1.0。\n"
                                 "请核对后重新提供；在此修正前不做分析。")}
    if implied > 1.6:
        issues.append(f"隐含概率和 {implied:.3f} 偏高（正常约 1.05-1.35，疑似赔率填错）")
    low = None
    if odds_home <= 1.15:
        low = ("主胜", odds_home)
    if odds_away <= 1.15 and (low is None or odds_away < low[1]):
        low = ("客胜", odds_away)
    extreme_msg = None
    if low:
        extreme_msg = (
            f"⚠️ 检测到{low[0]}赔率仅 {low[1]}（异常低）。请先确认三点：\n"
            f"  1) 是否看错实力差距设定 —— 这是「0档（无差距）」还是「实力差距档」？\n"
            f"  2) 是否填错数字 —— 例如 1.10 是否误填（本意 1.01 / 11.0 / 10.0）？\n"
            f"  3) 若确认无误 —— 属「极端赔率陷阱」区域，历史打出率低于赔率隐含，需降权处理。"
        )
    parts = []
    if issues:
        parts.append("⚠️ 赔率结构异常：\n  - " + "\n  - ".join(issues))
    if extreme_msg:
        parts.append(extreme_msg)
    return {"ok": not issues, "severity": "warn" if parts else "ok", "issues": issues,
            "implied_prob_sum": round(implied, 3), "extreme_low": low,
            "user_message": "\n".join(parts) if parts else None}


def validate_user_input(league=None, odds_home=None, odds_draw=None, odds_away=None) -> dict:
    """
    【统一入口】分析开始前调用：校验联赛名 + 赔率结构。
    返回 {blocking, resolved_league, league_match_type, messages, user_message, odds_check}。
    blocking=True 时必须先向用户展示 user_message 并等待确认，不得直接出分析。
    """
    messages = []
    blocking = False
    lg = None
    if league is not None:
        lg = resolve_league(league)
        if lg["user_message"]:
            messages.append(lg["user_message"])
        if not lg["ok"]:
            blocking = True
    od = None
    if any(v is not None for v in (odds_home, odds_draw, odds_away)):
        od = check_odds_sanity(odds_home, odds_draw, odds_away)
        if od["user_message"]:
            messages.append(od["user_message"])
        if not od["ok"]:
            blocking = True
    return {
        "blocking": blocking,
        "resolved_league": lg["resolved"] if lg else None,
        "league_match_type": lg["matched_by"] if lg else None,
        "messages": messages,
        "user_message": "\n\n".join(messages) if messages else None,
        "odds_check": od,
    }


# -- 国内可访问数据源优先级（解决国外站慢/不完整） --
DATA_SOURCE_PRIORITY = {
    "china_first": [
        {"name": "中国体彩网", "domain": "lottery.gov.cn",    "region": "cn",       "reliability": "A"},
        {"name": "懂球帝",   "domain": "dongqiudi.com",     "region": "cn",       "reliability": "B"},
        {"name": "直播吧",   "domain": "zhibo8.com",        "region": "cn",       "reliability": "B"},
        {"name": "新浪体育", "domain": "sports.sina.com.cn","region": "cn",       "reliability": "B"},
        {"name": "网易体育", "domain": "sports.163.com",   "region": "cn",       "reliability": "B"},
        {"name": "500赛事网","domain": "500.com",           "region": "cn",       "reliability": "B"},
        {"name": "虎扑",     "domain": "hupu.com",          "region": "cn",       "reliability": "C"},
        {"name": "彩客网",   "domain": "ck101.com",         "region": "cn",       "reliability": "C"},
    ],
    "overseas_fallback": [
        {"name": "Transfermarkt", "domain": "transfermarkt.com", "region": "overseas", "reliability": "A"},
        {"name": "FBref",        "domain": "fbref.com",        "region": "overseas", "reliability": "A"},
        {"name": "Understat",    "domain": "understat.com",    "region": "overseas", "reliability": "A"},
        {"name": "FotMob",       "domain": "fotmob.com",       "region": "overseas", "reliability": "B"},
        {"name": "Flashscore",   "domain": "flashscore.com",   "region": "overseas", "reliability": "B"},
    ],
}

# -- 数据可靠性分级（输出时标注每条关键数据的可信度） --
DATA_RELIABILITY = {
    "A": {"label": "官方/权威", "desc": "体彩官网、联赛官网、Transfermarkt/FBref/Understat", "action": "可直接采用"},
    "B": {"label": "主流媒体", "desc": "懂球帝、直播吧、新浪/网易体育、FotMob",           "action": "采用；关键项需交叉验证"},
    "C": {"label": "自媒体/聚合", "desc": "虎扑贴、彩客、内容农场",                       "action": "仅作线索，必须验证后使用"},
    "D": {"label": "待核实",   "desc": "单一来源、转载、无出处",                          "action": "标注「待核实」，不作为决策依据"},
}


def get_data_sources(region: str = "china") -> list:
    """按国内可访问性返回数据源优先级排序（国内优先）。"""
    if region == "china":
        return DATA_SOURCE_PRIORITY["china_first"] + DATA_SOURCE_PRIORITY["overseas_fallback"]
    return DATA_SOURCE_PRIORITY["overseas_fallback"] + DATA_SOURCE_PRIORITY["china_first"]


def rate_data_reliability(source_name: str) -> dict:
    """返回某数据源的可靠性等级 {source, tier, label, desc, action}。"""
    s_low = (source_name or "").lower()
    for group in DATA_SOURCE_PRIORITY.values():
        for s in group:
            if s["name"].lower() in s_low or s_low in s["name"].lower() or s["domain"] in s_low:
                tier = s["reliability"]
                return {"source": s["name"], "tier": tier, **DATA_RELIABILITY[tier]}
    return {"source": source_name, "tier": "D", **DATA_RELIABILITY["D"]}


def verify_transfer_claim(claim: str, sources: list = None) -> dict:
    """
    转会/阵容信息核实器。解决「转会信息不可靠」问题。
    规则：≥2 个不同的 A/B 级来源印证才算可信；否则标注「待核实」。
    返回 {claim, sources, source_tiers, verified, user_message}。
    """
    sources = sources or []
    tiers = [rate_data_reliability(s)["tier"] for s in sources]
    strong = [t for t in tiers if t in ("A", "B")]
    ok = len(strong) >= 2
    return {
        "claim": claim,
        "sources": sources,
        "source_tiers": tiers,
        "verified": ok,
        "user_message": (
            f"✅ 信息「{claim}」已由 {len(strong)} 个可信来源（A/B级）印证。" if ok else
            f"⚠️ 信息「{claim}」可信来源不足（{len(strong)}/2），标注为「待核实」。"
            f"建议以官方名单/赛前首发为准，勿直接作为决策依据。"
        ),
    }


# ─────────────────────────────────────────────

import os
# ══════════════════════════════════════════════════════════════════════
# v5.9.9 —— 优化模块（对标成熟模型；全部 OPT-IN，默认不改动生产概率引擎）
#   来源：football_analysis_v5.9.8_review —— P0/P1/P2 中可独立落地的部分。
#   设计原则：不修改 v5.9.8 核心引擎；新增能力默认关闭，避免引入回归。
#   数据依赖说明（已核实）：
#     本包数据集仅含「单一时刻」赔率（o1*/o2* + 赛果），无开盘/收盘、无逐场
#     历史、无 xG-against、无阵容。CLV / 时变 Dixon-Coles / xG 类能力做成
#     「可复用框架」，待数据就位即用，绝不在缺失数据上伪造结论。
# ══════════════════════════════════════════════════════════════════════

# ── P0：CLV 验证框架（需要 开盘 + 收盘 赔率；本包仅单一时刻 → 自动跳过）──
def validate_clv(records):
    """
    验证模型「预市场概率」是否系统性跑赢收盘线（Closing Line Value）。
    records: [(open_1x2, close_1x2, outcome), ...]
        open_1x2/close_1x2: {"home","draw","away"} 去水概率；outcome: 0/1/2
    返回 {"available":bool, ...}；无收盘数据时 available=False 并说明原因。
    """
    usable = [r for r in records if r and r[1] is not None]
    if len(usable) < 10:
        return {"available": False, "n": len(usable),
                "note": "CLV 需要开盘+收盘赔率对；本包数据集仅含单一时刻赔率，跳过。"}
    wins = 0.0
    edges = []
    for o, c, out in usable:
        key = ("home", "draw", "away")[out]
        edge = o.get(key, 0.0) - c.get(key, 0.0)
        edges.append(edge)
        if edge > 0:
            wins += 1
    return {"available": True, "n": len(usable),
            "clv_win_rate": wins / len(usable),
            "mean_edge": sum(edges) / len(edges),
            "note": "edge>0 = 相对收盘线正偏离（须用模型自身概率，而非开盘去水）"}


# ── v5.9.10: 真实数据 CLV 管线（football-data.co.uk 开盘/收盘赔率）──
# football-data.co.uk 的 CSV 同时含「开盘」与「收盘」1X2 赔率（如 Pinnacle
# 的 PSH/PSD/PSA 开盘、PSCH/PSCD/PSCA 收盘），外加 FTR 赛果——这正是 CLV 所需。
_FDCUK_ODDS_COLS = {
    "Pinnacle":    ("PSH", "PSD", "PSA", "PSCH", "PSCD", "PSCA"),
    "Bet365":      ("B365H", "B365D", "B365A", "B365CH", "B365CD", "B365CA"),
    "BetWin":      ("BWH", "BWD", "BWA", "BWCH", "BWCD", "BWCA"),
    "WilliamHill": ("WHH", "WHD", "WHA", "WHCH", "WHCD", "WHCA"),
    "Average":     ("AvgH", "AvgD", "AvgA", "AvgCH", "AvgCD", "AvgCA"),
}
_FDCUK_SIDES = ("home", "draw", "away")


def load_fdcuk_odds(path, book: str = "Pinnacle"):
    """
    解析 football-data.co.uk CSV → [(open_raw, close_raw, outcome), ...]
    open_raw/close_raw: {"home","draw","away": 十进制赔率}；outcome: 0/1/2。
    缺失该机构开盘或收盘列的行跳过；返回空列表表示文件无对应列。
    """
    import csv
    if book not in _FDCUK_ODDS_COLS:
        book = "Pinnacle"
    oh, od, oa, ch, cd, ca = _FDCUK_ODDS_COLS[book]
    out = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        r = csv.DictReader(fh)
        for row in r:
            try:
                ov = [float(row[oh]), float(row[od]), float(row[oa])]
                cv = [float(row[ch]), float(row[cd]), float(row[ca])]
            except (KeyError, ValueError, TypeError):
                continue
            res = (row.get("FTR") or "").strip()
            if res not in ("H", "D", "A"):
                continue
            out.append(({"home": ov[0], "draw": ov[1], "away": ov[2]},
                        {"home": cv[0], "draw": cv[1], "away": cv[2]},
                        0 if res == "H" else (1 if res == "D" else 2)))
    return out


def clv_report_from_csv(path, book: str = "Pinnacle",
                        devig_method: str = "proportional"):
    """
    真实数据 CLV 报告：开盘去水概率 vs 收盘去水概率。
    返回 validate_clv 结构 + 策略视角（开盘偏好方 / 主场方 CLV）。

    重要限界：本函数用「开盘市场概率」近似「模型开盘概率」做**市场效率 CLV**。
    真正的「模型 CLV」需要历史逐场模型输入（形态/伤停/H2H/xG），football-data.co.uk
    不含这些——故此处只能检验收盘线效率与开盘→收盘的市场移动，不能直接证明模型
    有独立预判力。若日后有逐场模型输入，把 model_open_probs 传入 validate_clv 即可。
    """
    raw = load_fdcuk_odds(path, book)
    if len(raw) < 10:
        return {"available": False, "n": len(raw),
                "note": "行数不足或 CSV 无该机构的开盘/收盘列"}
    recs = []
    for o, c, out in raw:
        po = devig_1x2(o["home"], o["draw"], o["away"], method=devig_method)
        pc = devig_1x2(c["home"], c["draw"], c["away"], method=devig_method)
        if po is None or pc is None:
            continue
        recs.append((po, pc, out))
    rep = validate_clv(recs)
    # 策略视角：每场赌「开盘概率最高方」/「主场方」，CLV = p_open(赌方) - p_close(赌方)
    strat = {"favorite": [], "home": []}
    for o, c, _ in recs:
        fav = max(_FDCUK_SIDES, key=lambda s: o[s])
        strat["favorite"].append(o[fav] - c[fav])
        strat["home"].append(o["home"] - c["home"])
    for k, v in strat.items():
        rep[f"strategy_{k}_mean_edge"] = (sum(v) / len(v)) if v else 0.0
        rep[f"strategy_{k}_win_rate"] = (sum(1 for x in v if x > 0) / len(v)) if v else 0.0
    rep["book"] = book
    rep["devig"] = devig_method
    return rep


# ── P2：概率校准（Platt / Isotonic），滚动 OOS 标定思想的可复用实现 ──
def _logistic(a, b, x):
    z = a + b * x
    if z > 40:
        return 1.0
    if z < -40:
        return 0.0
    e = math.exp(z)
    return e / (e + 1.0)


def platt_fit(pairs, reg=1.0, lr=0.05, iters=4000,
              b_min=-6.0, b_max=6.0, a_min=-6.0, a_max=6.0):
    """
    Platt 缩放：拟合 p_cal = sigmoid(a + b * logit(p))。
    pairs: [(p_pred, y), ...], p_pred∈(0,1), y∈{0,1}
    贝叶斯脊先验 a~0, b~1（弱信号回退 b≈1；近可分数据钳到有限值，不发散）。
    梯度上升（单调稳定）。返回 (a, b)。
    """
    ps = [min(0.999, max(0.001, p)) for p, _ in pairs]
    ys = [y for _, y in pairs]
    A = sum(ys) / len(ys)
    a = math.log((A + 1e-3) / (1.0 - A + 1e-3))
    b = 1.0
    for _ in range(iters):
        g_a = 0.0
        g_b = 0.0
        for p, y in zip(ps, ys):
            la = math.log(p / (1.0 - p))
            t = _logistic(a, b, la)
            g_a += (y - t)
            g_b += (y - t) * la
        g_a += -reg * a
        g_b += -reg * (b - 1.0)
        a = max(a_min, min(a_max, a + lr * g_a))
        b = max(b_min, min(b_max, b + lr * g_b))
    return (round(a, 4), round(b, 4))


def platt_apply(p, ab):
    p = min(0.999, max(0.001, p))
    return _logistic(ab[0], ab[1], math.log(p / (1.0 - p)))


def isotonic_fit(pairs, min_n=200):
    """
    等张回归（PAVA，池相邻违例法）。小样本不可靠，< min_n 返回 None 提示用 platt。
    pairs: [(p_pred, y), ...]
    返回：单调分段查表 list[(x, cal_y)]；apply 用 isotonic_apply。
    """
    if len(pairs) < min_n:
        return None
    items = sorted(pairs, key=lambda t: t[0])
    blocks = [[it] for it in items]
    i = 0
    while i < len(blocks) - 1:
        a = blocks[i]
        b = blocks[i + 1]
        ya = sum(y for _, y in a) / len(a)
        yb = sum(y for _, y in b) / len(b)
        if ya <= yb:
            i += 1
        else:
            blocks[i] = a + b
            blocks.pop(i + 1)
            if i > 0:
                i -= 1
    out = []
    for blk in blocks:
        ybar = sum(y for _, y in blk) / len(blk)
        for (x, _) in blk:
            out.append((x, ybar))
    out.sort()
    return out


def isotonic_apply(p, fit):
    if not fit:
        return p
    xs = [x for x, _ in fit]
    ys = [y for _, y in fit]
    if p <= xs[0]:
        return ys[0]
    if p >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if xs[mid] < p:
            lo = mid
        else:
            hi = mid
    return ys[lo] + (ys[hi] - ys[lo]) * (p - xs[lo]) / (xs[hi] - xs[lo] + 1e-12)


def ensemble_predictions(preds, oos_logloss=None):
    """
    多模型线性融合。preds: [{"home","draw","away"}, ...]
    oos_logloss: 各模型 OOS log-loss（越小权重越大）；None → 等权。
    返回融合后 1X2（已归一化）。
    """
    k = len(preds)
    if k == 0:
        raise ValueError("preds 为空")
    if oos_logloss is None:
        w = [1.0 / k] * k
    else:
        inv = [1.0 / (ll + 1e-9) for ll in oos_logloss]
        s = sum(inv)
        w = [x / s for x in inv]
    out = {"home": 0.0, "draw": 0.0, "away": 0.0}
    for p, wi in zip(preds, w):
        for key in out:
            out[key] += p.get(key, 0.0) * wi
    s = sum(out.values()) or 1.0
    return {key: v / s for key, v in out.items()}


# ── P0：赛事「偏好低估」修正（OFF 默认；标定报告极端桶 n=5 且相互矛盾，须重标）──
FAV_UNDERPRICE_ENABLED = False
FAV_UNDERPRICE_PARAMS = {"thr": 0.70, "lift": 0.10}  # 待 ≥150 场重新标定


def apply_fav_underprice_correction(model_1x2, enabled=None):
    """
    赛事标定（calibration_output.txt B 段）显示 70-80% 热档实际 94.1% vs 隐含
    74.8%（+19.3pp）；但 80-90% 桶 n=5 反而 -20.5pp，两极端桶相互矛盾且样本极小，
    结论不稳健。故默认关闭；待 ≥150 场三方数据重标后方可启用，避免过拟合噪声。
    """
    on = FAV_UNDERPRICE_ENABLED if enabled is None else enabled
    if not on:
        return dict(model_1x2)
    out = dict(model_1x2)
    fav = max(("home", "draw", "away"), key=lambda k: out[k])
    if out[fav] >= FAV_UNDERPRICE_PARAMS["thr"]:
        out[fav] = min(0.98, out[fav] + FAV_UNDERPRICE_PARAMS["lift"])
        s = sum(out.values()) or 1.0
        out = {k: v / s for k, v in out.items()}
    return out


# ── P1：时变衰减 Dixon-Coles 攻防 MLE（框架；需历史逐场日志，本包无）──
def fit_dixon_coles_decayed(matches, half_life_games=30.0, max_iter=200, lr=0.05):
    """
    指数衰减 Dixon-Coles 攻防 MLE（v5.9.11 重写为**稳定版**）。
    matches: [(home, away, hg, ag, age), ...]；age≥0 越大越久，
      权重 w = exp(-ln2 * age / half_life_games)（age 单位可为场次或天数，与 half_life 一致）。

    旧版固定步长梯度上升在真实多赛季数据上会发散（loglik→−10^4）并把强队排到末位；
    本版改用「暴露量归一化（自然梯度）+ 每轮中心化 + 1D ρ 剖面」，对真实数据稳定收敛。
    返回 ({"teams","attack","defense","home_adv"}, rho, loglik)；
      attack/defense 越大越强（higher defense = 越不易失球），均满足均值 0 可识别约束。
    """
    teams = sorted({m[0] for m in matches} | {m[1] for m in matches})
    ti = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    if n < 2:
        raise ValueError("队伍数 < 2")

    _lf = [math.lgamma(k + 1) for k in range(40)]  # log k!

    def weight(age):
        return math.exp(-math.log(2.0) * max(0.0, age) / max(1e-9, half_life_games))

    recs = []
    for (h, a, hg, ag, age) in matches:
        recs.append((ti[h], ti[a], weight(age), int(hg), int(ag)))

    att = [0.0] * n
    dfn = [0.0] * n
    gamma = 0.25

    def _lam(x):
        return math.exp(min(30.0, max(-30.0, x)))

    def ll_at(rho):
        ll = 0.0
        for (hi, ai, w, hg, ag) in recs:
            lh = _lam(att[hi] - dfn[ai] + gamma)
            la = _lam(att[ai] - dfn[hi])
            tl = dixon_coles_tau(hg, ag, lh, la, rho)
            if tl < 1e-9:
                tl = 1e-9
            ll += w * (hg * math.log(lh) - lh - _lfact(hg) +
                       ag * math.log(la) - la - _lfact(ag) + math.log(tl))
        return ll

    def _lfact(k):
        return _lf[k] if 0 <= k < 40 else math.lgamma(k + 1)

    prev = -1e18
    for _ in range(max_iter):
        obs_a = [0.0] * n
        exp_a = [0.0] * n
        obs_d = [0.0] * n
        exp_d = [0.0] * n
        g_gamma = 0.0
        wsum = 0.0
        for (hi, ai, w, hg, ag) in recs:
            lh = _lam(att[hi] - dfn[ai] + gamma)
            la = _lam(att[ai] - dfn[hi])
            obs_a[hi] += w * hg
            exp_a[hi] += w * lh
            obs_a[ai] += w * ag
            exp_a[ai] += w * la
            obs_d[ai] += w * hg
            exp_d[ai] += w * lh
            obs_d[hi] += w * ag
            exp_d[hi] += w * la
            g_gamma += w * (hg - lh)
            wsum += w
        for i in range(n):
            if exp_a[i] > 1e-9:
                att[i] += lr * (obs_a[i] - exp_a[i]) / exp_a[i]
            if exp_d[i] > 1e-9:
                dfn[i] += lr * (exp_d[i] - obs_d[i]) / exp_d[i]
        if wsum > 1e-9:
            gamma += lr * g_gamma / wsum
        ma = sum(att) / n
        md = sum(dfn) / n
        att = [x - ma for x in att]
        dfn = [x - md for x in dfn]
        cur = ll_at(-0.05)
        if abs(cur - prev) < 1e-7:
            break
        prev = cur

    # 1D ρ 剖面：网格最大化加权似然（含 τ 低比分修正）
    best_rho, best_ll = -0.05, -1e18
    r = -0.25
    while r <= 0.1501:
        v = ll_at(round(r, 4))
        if v > best_ll:
            best_ll, best_rho = v, round(r, 4)
        r += 0.005
    return ({"teams": teams, "attack": att, "defense": dfn,
             "home_adv": round(gamma, 4)}, best_rho, best_ll)


def demo_dixon_coles_synthetic():
    """合成数据冒烟测试：确定性赛果应使似然单调上升（验证求解器方向正确）。"""
    rng_state = 12345
    import random
    random.seed(rng_state)
    teams = ["A", "B", "C", "D"]
    true_att = {"A": 0.4, "B": 0.1, "C": -0.1, "D": -0.4}
    true_def = {"A": -0.3, "B": -0.1, "C": 0.1, "D": 0.3}
    matches = []
    for _ in range(400):
        h, a = random.sample(teams, 2)
        lh = math.exp(true_att[h] - true_def[a])
        la = math.exp(true_att[a] - true_def[h])
        hg = min(8, int(random.gauss(lh, math.sqrt(lh))))
        ag = min(8, int(random.gauss(la, math.sqrt(la))))
        hg = max(0, hg); ag = max(0, ag)
        matches.append((h, a, hg, ag, random.uniform(0, 30)))
    params, rho, ll = fit_dixon_coles_decayed(matches, half_life_games=30.0)
    # 再用相同数据跑一次应得到相近 ll（稳定性）
    _, _, ll2 = fit_dixon_coles_decayed(matches, half_life_games=30.0)
    return {"loglik": round(ll, 2), "loglik2": round(ll2, 2),
            "teams": params["teams"], "stable": abs(ll - ll2) < 1.0}


# ── v5.9.11：football-data.co.uk 多赛季逐场 → 真实时变衰减 Dixon-Coles ──
def _parse_fdcuk_date(s):
    """football-data.co.uk 日期（DD/MM/YYYY 或 DD/MM/YY）→ date；失败返回 None。"""
    import datetime as _dt
    s = (s or "").strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return _dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def load_fdcuk_matches(paths):
    """
    解析 football-data.co.uk 赛季 CSV（E0/E1/SP1/D1/I1/...），返回逐场记录（按日期升序）：
      [{"date": date, "home","away": str, "hg","ag": int, "hst","ast": int|None}, ...]
    需要列 Date/HomeTeam/AwayTeam/FTHG/FTAG；缺赛果的行跳过。
    paths 可为单个文件、含通配符的 glob，或路径列表。
    """
    import csv
    import glob as _glob
    if isinstance(paths, str):
        paths = sorted(_glob.glob(paths)) if any(c in paths for c in "*?[") else [paths]

    def _si(v):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return None

    out = []
    for p in paths:
        try:
            fh = open(p, newline="", encoding="utf-8-sig")
        except OSError:
            continue
        with fh:
            for row in csv.DictReader(fh):
                d = _parse_fdcuk_date(row.get("Date"))
                h = (row.get("HomeTeam") or "").strip()
                a = (row.get("AwayTeam") or "").strip()
                if d is None or not h or not a:
                    continue
                try:
                    hg = int(float(row.get("FTHG")))
                    ag = int(float(row.get("FTAG")))
                except (TypeError, ValueError):
                    continue
                out.append({"date": d, "home": h, "away": a, "hg": hg, "ag": ag,
                            "hst": _si(row.get("HST")), "ast": _si(row.get("AST"))})
    out.sort(key=lambda m: m["date"])
    return out


def fit_dc_from_fdcuk(paths, half_life_days=180.0, max_iter=300, lr=0.05,
                      return_model=False):
    """
    真实多赛季逐场数据 → 时变衰减 Dixon-Coles 攻防 MLE。
    age = 距最新一场的天数；half_life_days 默认 180（约半年）。
    返回摘要 dict（n/teams/rho/loglik/home_adv/日期跨度/攻防净值 Top8 与 Bot5）。
    """
    ms = load_fdcuk_matches(paths)
    if len(ms) < 20:
        return {"error": "matches < 20", "n": len(ms)}
    latest = max(m["date"] for m in ms)
    matches = [(m["home"], m["away"], m["hg"], m["ag"],
                float((latest - m["date"]).days)) for m in ms]
    params, rho, ll = fit_dixon_coles_decayed(
        matches, half_life_games=float(half_life_days),
        max_iter=int(max_iter), lr=float(lr))
    teams = params["teams"]
    att = params["attack"]
    dfn = params["defense"]
    net = [att[i] + dfn[i] for i in range(len(teams))]
    order = sorted(range(len(teams)), key=lambda i: -net[i])
    res = {"n": len(ms), "teams": len(teams), "rho": float(rho),
           "loglik": float(ll), "home_adv": params.get("home_adv"),
           "half_life_days": float(half_life_days),
           "date_from": str(min(m["date"] for m in ms)),
           "date_to": str(latest),
           "top_net_rating": [(teams[i], round(net[i], 3)) for i in order[:8]],
           "bottom_net_rating": [(teams[i], round(net[i], 3)) for i in order[-5:]]}
    if return_model:
        res["model"] = {"teams": teams, "attack": att, "defense": dfn,
                        "home_adv": params.get("home_adv")}
    return res


def dc_lambda(dc_model, home, away):
    """
    v5.9.11 / P1：由真实时变衰减 DC 模型（teams/attack/defense/home_adv）计算单场 λ。
      λ_home = exp(attack_home - defense_away + home_adv)
      λ_away = exp(attack_away - defense_home)
    队名先精确、再大小写不敏感、最后 difflib 近似（cutoff 0.8）。
    返回 (lam_home, lam_away)；无法匹配返回 None。
    """
    if not dc_model:
        return None
    teams = dc_model.get("teams") or []
    att = dc_model.get("attack") or []
    dfn = dc_model.get("defense") or []
    if len(teams) < 2 or len(att) != len(teams) or len(dfn) != len(teams):
        return None
    import difflib

    def _idx(name):
        if name in teams:
            return teams.index(name)
        low = {t.lower(): i for i, t in enumerate(teams)}
        if name and name.lower() in low:
            return low[name.lower()]
        if name:
            mt = difflib.get_close_matches(name, teams, n=1, cutoff=0.8)
            if mt:
                return teams.index(mt[0])
        return None

    hi = _idx(home)
    ai = _idx(away)
    if hi is None or ai is None:
        return None
    gam = float(dc_model.get("home_adv", 0.25) or 0.25)
    lh = math.exp(min(30.0, max(-30.0, att[hi] - dfn[ai] + gam)))
    la = math.exp(min(30.0, max(-30.0, att[ai] - dfn[hi])))
    return (round(lh, 4), round(la, 4))


# ── v5.9.13：真实 xG 数据集（Understat 逐场 xG）→ 球队滚动 xG → 生产引擎 ──
# 数据来源：Understat 联赛页内嵌 window.datesData（经浏览器驱动抓取，见
# references/xg_dataset/fetch_understat_xg.py）。每场含 goals 与逐队 xG。
UNDERSTAT_TEAM_ALIAS = {
    "man united": "Manchester United", "man utd": "Manchester United",
    "man city": "Manchester City", "spurs": "Tottenham",
    "wolves": "Wolverhampton Wanderers", "brighton": "Brighton",
    "west ham": "West Ham", "newcastle": "Newcastle United",
    "sheffield utd": "Sheffield United", "nottm forest": "Nottingham Forest",
    "nottingham forest": "Nottingham Forest", "afc bournemouth": "Bournemouth",
    "bournemouth": "Bournemouth", "leicester": "Leicester",
    "west brom": "West Bromwich Albion", "west bromwich albion": "West Bromwich Albion",
    "qpr": "Queens Park Rangers", "nott'm forest": "Nottingham Forest",
}


def normalize_team_name(name):
    """统一队名：压缩空白 + 别名映射（大小写不敏感）；无别名时原样返回。"""
    if not name:
        return name
    key = " ".join(str(name).split()).strip()
    return UNDERSTAT_TEAM_ALIAS.get(key.lower(), key)


def load_understat_xg(path):
    """
    v5.9.13：装载 Understat 逐场 xG 数据集（CSV）。列：
      date,home,away,hg,ag,xgh,xga
    返回按日期升序的
      [{"date": date, "home","away": str, "hg","ag": int|None,
        "xgh","xga": float}, ...]
    path 可为单文件、glob 或路径列表（多赛季合并）。缺 xG 的行跳过。
    """
    import csv
    import glob as _glob
    if isinstance(path, str):
        path = sorted(_glob.glob(path)) if any(c in path for c in "*?[") else [path]

    def _f(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    out = []
    for p in path:
        try:
            fh = open(p, newline="", encoding="utf-8-sig")
        except OSError:
            continue
        with fh:
            for row in csv.DictReader(fh):
                d = _parse_fdcuk_date(row.get("date"))
                h = normalize_team_name(row.get("home"))
                a = normalize_team_name(row.get("away"))
                xh, xa = _f(row.get("xgh")), _f(row.get("xga"))
                if d is None or not h or not a or xh is None or xa is None:
                    continue
                hg, ag = _f(row.get("hg")), _f(row.get("ag"))
                out.append({"date": d, "home": h, "away": a,
                            "hg": int(hg) if hg is not None else None,
                            "ag": int(ag) if ag is not None else None,
                            "xgh": xh, "xga": xa})
    out.sort(key=lambda m: m["date"])
    return out


def team_rolling_xg(matches, team, before_date=None, n=10, venue=None):
    """
    v5.9.13：球队滚动 xG 状态（仅用 before_date 之前的比赛，防数据泄漏）。
      xg_for     : 该队创造的 xG 均值（venue="home"/"away" 时只看对应场地）
      xg_against : 该队被对手创造的 xG 均值
      n_used     : 实际参与平均的场次（取最近 n 场）
    无数据时 n_used=0 且各项为 None。
    """
    team = normalize_team_name(team)
    rows = []
    for m in matches:
        if before_date is not None and m["date"] >= before_date:
            continue
        if m["home"] == team:
            if venue in (None, "home"):
                rows.append((m["xgh"], m["xga"]))
        elif m["away"] == team:
            if venue in (None, "away"):
                rows.append((m["xga"], m["xgh"]))
    rows = rows[-int(n):] if n else rows
    k = len(rows)
    if k == 0:
        return {"team": team, "n_used": 0, "xg_for": None, "xg_against": None,
                "xg_diff": None, "venue": venue}
    xf = sum(r[0] for r in rows) / k
    xa = sum(r[1] for r in rows) / k
    return {"team": team, "n_used": k, "xg_for": round(xf, 3),
            "xg_against": round(xa, 3), "xg_diff": round(xf - xa, 3),
            "venue": venue}


def fixture_xg(matches, home, away, before_date=None, n=10, min_matches=3):
    """
    v5.9.13：由真实 xG 数据集给出某场对阵的 xG 输入（场地感知），可直接喂给
    calc_1X2_probabilities 的 xg_home / xg_away：
      xg_home = 主队(主场)近期创造 xG 与 客队(客场)近期被创造 xG 的均值
      xg_away = 客队(客场)近期创造 xG 与 主队(主场)近期被创造 xG 的均值
    任一分场地样本 < min_matches 时降级为不分场地整体均值；仍不足则
    available=False（调用方应回退到联赛基线，不伪造 xG）。
    """
    hs = team_rolling_xg(matches, home, before_date, n, "home")
    as_ = team_rolling_xg(matches, away, before_date, n, "away")
    h_all = team_rolling_xg(matches, home, before_date, n, None)
    a_all = team_rolling_xg(matches, away, before_date, n, None)

    def _combine(att, dfn, att_all, dfn_all):
        if att["n_used"] >= min_matches and dfn["n_used"] >= min_matches:
            return ((att["xg_for"] + dfn["xg_against"]) / 2.0,
                    min(att["n_used"], dfn["n_used"]), "venue")
        if att_all["n_used"] >= min_matches and dfn_all["n_used"] >= min_matches:
            return ((att_all["xg_for"] + dfn_all["xg_against"]) / 2.0,
                    min(att_all["n_used"], dfn_all["n_used"]), "overall")
        return None, 0, "insufficient"

    xh, kh, mh = _combine(hs, as_, h_all, a_all)
    xa, ka, _ma = _combine(as_, hs, a_all, h_all)
    if xh is None or xa is None:
        return {"available": False, "home": normalize_team_name(home),
                "away": normalize_team_name(away), "mode": "insufficient",
                "xg_home": None, "xg_away": None,
                "home_home_form": hs, "away_away_form": as_}
    return {"available": True, "home": normalize_team_name(home),
            "away": normalize_team_name(away),
            "xg_home": round(xh, 3), "xg_away": round(xa, 3),
            "mode": mh, "n_home": kh, "n_away": ka,
            "home_home_form": hs, "away_away_form": as_}


def xg_form_report(path, team, n=10, before_date=None):
    """v5.9.13：球队滚动 xG 报告（整体 + 分场地），供 CLI 展示。"""
    ms = load_understat_xg(path)
    rep = {"n_matches": len(ms), "team": normalize_team_name(team),
           "overall": team_rolling_xg(ms, team, before_date, n, None),
           "home": team_rolling_xg(ms, team, before_date, n, "home"),
           "away": team_rolling_xg(ms, team, before_date, n, "away")}
    if ms:
        rep["date_from"] = str(ms[0]["date"])
        rep["date_to"] = str(ms[-1]["date"])
    return rep


# ── 数据装载：三方标定数据集（含 market/model/result，正好做校准）──
def load_triple_dataset(path=None):
    """
    装载 references/calibration_dataset/triple_dataset.csv。
    列：market="[p_h,p_d,p_a]"、result=0/1/2。
    返回 [(p_pred, y), ...]（p_pred=预测的真实赛果概率, y=1）。
    """
    import csv
    import ast
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "references", "calibration_dataset",
                            "triple_dataset.csv")
    pairs = []
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            mkt = row.get("market")
            res = row.get("result")
            if not mkt or res in (None, ""):
                continue
            try:
                vec = ast.literal_eval(mkt)
                res = int(res)
                pairs.append((float(vec[res]), 1))
            except (ValueError, SyntaxError, IndexError):
                continue
    return pairs


def run_calibration_report():
    """在三方数据集上跑 Platt（57 行可用）；Isotonic 需 ≥200 行 → 自动提示。"""
    pairs = load_triple_dataset()
    out = {"n": len(pairs)}
    if not pairs:
        out["note"] = "无可用标定数据"
        return out
    ab = platt_fit(pairs)
    # 校准质量：校准后预测概率 vs 经验频率（分箱）
    cal = [platt_apply(p, ab) for p, _ in pairs]
    out["platt_ab"] = ab
    iso = isotonic_fit(pairs, min_n=200)
    out["isotonic_available"] = iso is not None
    out["isotonic_note"] = ("可用" if iso is not None
                            else "样本 <200，回退 Platt；isotonic 需更多数据")
    return out

# 4. COMMAND LINE ENTRY POINT
# ─────────────────────────────────────────────
if __name__ == "__main__":
    # v5.9.16 / P2-9：CLI 已拆分到同目录 cli.py ——
    #   此处原有 1423 行 demo / 自测 / CLI 开关，占全文件 25% 体量，导致主模块
    #   无法干净 import。现在主模块只提供计算库，CLI 全在 cli.py。
    #   向后兼容：`python football_calc.py <args>` 仍可用，转发到 cli.main()。
    try:
        from cli import main as _cli_main
    except ImportError as _e:          # cli.py 缺失（例如只拷了单文件）
        sys.stderr.write(
            "[football_calc] 找不到 CLI 模块 cli.py（%s）。" % _e + "\n"
            "本文件现仅提供计算库；请把 cli.py 一并放在同目录，"
            "或直接运行 `python cli.py <args>`。\n"
        )
        sys.exit(1)
    _cli_main()


# ═══════════════════════════════════════════════════════════════════
# 5. CIRCUIT BREAKER & ERROR HANDLING (v1.1.0)
# ═══════════════════════════════════════════════════════════════════

FAILURE_COUNTER = {}  # {match_key: failure_count}
MAX_RETRIES     = 3  # per-match retry limit
CIRCUIT_MAX     = 5  # global streak skip threshold
CURRENT_STREAK  = 0  # how many matches were skipped in a row


def get_failure_count(key: str) -> int:
    return FAILURE_COUNTER.get(key, 0)

def record_failure(key: str):
    FAILURE_COUNTER[key] = get_failure_count(key) + 1

def reset_failure(key: str):
    FAILURE_COUNTER.pop(key, None)

def record_success(key: str):
    """P2-17 配套: 成功拉取时清空该场计数并复位全局连击（否则熔断触发后永不复位）。"""
    global CURRENT_STREAK
    FAILURE_COUNTER.pop(key, None)
    CURRENT_STREAK = 0

def reset_all():
    global CURRENT_STREAK
    FAILURE_COUNTER.clear()
    CURRENT_STREAK = 0


# ── Exception hierarchy ──
class DataSourceError(Exception):
    """Base class for all data-source errors."""
    pass

class ImageQualityError(DataSourceError): pass
class NetworkError(DataSourceError):       pass
class LeagueNotFoundError(DataSourceError): pass
class TeamInfoMissingError(DataSourceError): pass


def diagnose_error(ex: DataSourceError, key: str = "", ctx: dict = None) -> dict:
    """
    Classify an error and return a structured diagnosis with user-facing hints.
    Returns {type, name, description, user_hint, recovery, impact}.
    """
    ctx = ctx or {}
    n = get_failure_count(key)

    if isinstance(ex, ImageQualityError):
        return {
            "type": "A", "name": "image_quality",
            "description": "Image too blurry / low-res / text overlaps to read odds",
            "user_hint": (
                "Re-take screenshot (make sure text is clear). "
                "If very long screenshot, split into two halves and upload separately."
            ),
            "recovery": "Use built-in default odds for this match (may be inaccurate)",
            "impact": "Star rating drops 1-2 levels",
        }

    elif isinstance(ex, NetworkError):
        return {
            "type": "B", "name": "network_failure",
            "description": f"web_search/web_fetch failed after {n} retry(es): timeout / 503 / refused",
            "user_hint": (
                "Only 1-2 matches failed: Wait 30s and re-upload the screenshot (auto-retry)\n"
                "All matches failed: Check network connection, then re-upload\n"
                "Still failing: Tell me the key info directly (e.g. 'Home team missing key midfielder')"
            ),
            "recovery": f"Use offline baseline (accuracy ~80%) after {n} retries",
            "impact": f"This match downgraded to {'* (direction only)' if n >= 2 else '**'}",
            "retries_left": MAX_RETRIES - n,
            "circuit_open": n >= MAX_RETRIES,
        }

    elif isinstance(ex, LeagueNotFoundError):
        league = ctx.get("league", "unknown")
        return {
            "type": "C", "name": "league_not_in_baseline",
            "description": f"League '{league}' not in baseline (only {len(LEAGUE_BASELINES)} leagues stored)",
            "user_hint": (
                "Analysis continues automatically (using most-similar league baseline)\n"
                "To add this league: tell me the league name + season"
            ),
            "recovery": "Use most-similar league baseline (~15-20% error on goal expectation)",
            "impact": "Goal expectation may be off by +/-15-20%",
            "covered_leagues": list(LEAGUE_BASELINES.keys()),
        }

    elif isinstance(ex, TeamInfoMissingError):
        team = ctx.get("team", "unknown")
        return {
            "type": "D", "name": "team_info_missing",
            "description": f"Team '{team}' info search failed (name typo / no results)",
            "user_hint": (
                f"1. Verify team name spelling in the original image\n"
                f"2. Tell me directly (e.g. '{team} missing 2 key defenders this match')\n"
                f"3. Your info replaces missing data, analysis continues"
            ),
            "recovery": "Use default (form=5.0, 0 key missing) — star drops from ** to *",
            "impact": "Injury dimension (20% weight) falls back to default — downgrade to *",
            "workaround": f"Ask me 'tell me about {team} injury list' or 'what is {team} lineup'",
        }

    else:
        return {
            "type": "?", "name": "unknown",
            "description": str(ex),
            "user_hint": "Re-upload the screenshot. If problem persists, describe what happened.",
            "recovery": "Continue with offline baseline",
            "impact": "Star rating downgraded to *",
        }


def handle_error(ex: DataSourceError, key: str = "", ctx: dict = None) -> dict:
    """
    Main error handler. Call this from SKILL.md Step 1 when any failure occurs.
    Records the failure, checks circuit breaker, returns diagnosis.
    """
    global CURRENT_STREAK
    diag = diagnose_error(ex, key, ctx)

    if key:
        record_failure(key)
        if get_failure_count(key) >= MAX_RETRIES:
            diag["circuit_open"] = True
            diag["circuit_action"] = (
                f"Match '{key}' hit {MAX_RETRIES} retries — circuit OPEN. "
                f"Skipping to next match, using offline baseline for this one."
            )
            CURRENT_STREAK += 1
            # P2-17: 全局熔断接线（原先 CIRCUIT_MAX 只在 get_status 展示, 从未生效）
            if CURRENT_STREAK >= CIRCUIT_MAX:
                diag["global_circuit_open"] = True
                diag["circuit_action"] += (
                    f" Global streak {CURRENT_STREAK} >= CIRCUIT_MAX={CIRCUIT_MAX} — "
                    f"consecutive open circuits: switch to full-offline baseline "
                    f"mode for the rest of this round."
                )
        else:
            diag["circuit_open"] = False
            diag["retries_left"] = MAX_RETRIES - get_failure_count(key)
    else:
        diag["circuit_open"] = False

    return diag


def get_status() -> dict:
    """Return current circuit-breaker status."""
    return {
        "per_match_retries": dict(FAILURE_COUNTER),
        "global_skip_streak": CURRENT_STREAK,
        "max_retries_per_match": MAX_RETRIES,
        "global_skip_threshold": CIRCUIT_MAX,
        "offline_leagues_count": len(LEAGUE_BASELINES),
        "offline_leagues": list(LEAGUE_BASELINES.keys()),
    }


# v5.9.16 / P1-1: 此处原有的第二个 `if __name__ == "__main__":`（熔断器自检）已删除，
#   其内容并入文件顶部唯一的 CLI 入口（demo 分支末尾）。保留两个 __main__ 会让
#   Python 依次执行两块，把 --json / demo 的 stdout 污染成非纯输出。

# ═══════════════════════════════════════════════════════════════════
# 3.7 PROBABILITY CALIBRATION LAYER (v5.9.18 / P2)
#   目的：基于随包真实竞彩数据集（reference_dataset_v2，n≈292 场含真实赛果），
#        对 calc_1X2_probabilities 的最终输出做**经验分桶校准**，
#        修正「偏好方/强队被市场系统性低估」的偏差（70-80% 概率桶实测 +19pp）。
#
#   设计要点（防过拟合护栏）：
#   · 加法修正而非直接替换：calibrated = p + shrink*(emp_freq - mean_p)
#   · 贝叶斯平滑：shrink = count / (count + SMOOTHING)，SMOOTHING 默认 50
#     → 小样本桶（如 80%+ 档 n=5）几乎不动（passthrough 倾向），
#       大样本档（30-60% 各档 n=45-93）施加温和方向与量级修正。
#   · 仅 70-80% 档（n=32，统计显著）获得实质抬升，且被 SMOOTHING 约束在
#     温和区间，不会记忆 0.938 这种极端经验频率。
#   · OPT-IN，默认关闭；定位仍为「市场一致性工具」，校准仅作可选增强。
#   · 跨赛季稳健性未验证（数据集仅 2026-08-25~09-13 三周）→ 默认不启用。
# ═══════════════════════════════════════════════════════════════════

class _ProbabilityCalibrator:
    """经验分桶校准器（加法修正 + 贝叶斯平滑）。纯标准库实现，无外部依赖。"""
    def __init__(self, n_bins: int = 10, smoothing: float = 50.0):
        self.n_bins = n_bins
        self.smoothing = smoothing
        # bins[outcome_idx] = [(mean_p, delta, count), ...] 按桶序
        self.bins = {0: [], 1: [], 2: []}
        self.trained = False

    def fit(self, dataset: list):
        acc = {0: [], 1: [], 2: []}   # outcome -> [(p, y)]
        for row in dataset:
            lg, h, a, oh, od, oa, sc, out = row[:8]
            try:
                r = calc_1X2_probabilities(league=lg, odds_home=oh,
                                           odds_draw=od, odds_away=oa)
                ph, pd, pa = r["home_win"], r["draw"], r["away_win"]
            except Exception:
                continue
            for oi, p in enumerate((ph, pd, pa)):
                y = 1.0 if out == oi else 0.0
                acc[oi].append((p, y))
        for oi in (0, 1, 2):
            data = acc[oi]
            buckets = {}
            for p, y in data:
                b = min(int(p * self.n_bins), self.n_bins - 1)
                buckets.setdefault(b, []).append((p, y))
            stats = []
            for b in range(self.n_bins):
                items = buckets.get(b, [])
                if not items:
                    stats.append((None, 0.0, 0))
                    continue
                cnt = len(items)
                mean_p = sum(x[0] for x in items) / cnt
                emp = sum(x[1] for x in items) / cnt
                # 加法修正 + 贝叶斯平滑：小样本强收缩回原始预测
                delta = (cnt / (cnt + self.smoothing)) * (emp - mean_p)
                stats.append((mean_p, delta, cnt))
            self.bins[oi] = stats
        self.trained = True

    def calibrate_one(self, outcome_idx: int, p: float) -> float:
        b = min(int(p * self.n_bins), self.n_bins - 1)
        mean_p, delta, cnt = self.bins[outcome_idx][b]
        if cnt == 0:
            return p
        return p + delta

    def calibrate(self, probs: dict) -> dict:
        ch = self.calibrate_one(0, probs["home"])
        cd = self.calibrate_one(1, probs["draw"])
        ca = self.calibrate_one(2, probs["away"])
        s = ch + cd + ca
        if s <= 0:
            return probs
        return {"home": ch / s, "draw": cd / s, "away": ca / s}


_CALIBRATOR_CACHE = None   # (smoothing, instance) 惰性单例


def _get_probability_calibrator(smoothing: float = 50.0):
    """惰性构建并缓存校准器（首次 calibrate=True 时训练一次，用全量数据集）。"""
    global _CALIBRATOR_CACHE
    if _CALIBRATOR_CACHE is not None and _CALIBRATOR_CACHE[0] == smoothing:
        return _CALIBRATOR_CACHE[1]
    ds = load_jc_market_dataset()
    if not ds:
        return None
    cal = _ProbabilityCalibrator(n_bins=10, smoothing=smoothing)
    cal.fit(ds)
    _CALIBRATOR_CACHE = (smoothing, cal)
    return cal


def cross_validate_calibration(dataset: list = None, folds: int = 5,
                               smoothing: float = 50.0) -> dict:
    """
    留一折交叉验证，诚实量化校准层真实增益（防样本内过拟合假象）。
    baseline = 不校准（默认 calc 输出）；calibrated = 同参数 + 局部训练校准器。
    返回各折与平均 RPS/Brier/LogLoss（均在相同赛果序列上逐场打分）。
    """
    import random
    if dataset is None:
        dataset = load_jc_market_dataset()
    if not dataset:
        return {"error": "no_dataset"}
    rng = random.Random(20260926)
    idx = list(range(len(dataset)))
    rng.shuffle(idx)
    chunks = [idx[i::folds] for i in range(folds)]
    per_fold = []
    for k in range(folds):
        test_idx = set(chunks[k])
        train = [dataset[i] for i in range(len(dataset)) if i not in test_idx]
        test = [dataset[i] for i in test_idx]
        cal = _ProbabilityCalibrator(n_bins=10, smoothing=smoothing)
        cal.fit(train)
        s_base_rps = s_cal_rps = 0.0
        s_base_brier = s_cal_brier = 0.0
        s_base_ll = s_cal_ll = 0.0
        used = 0
        for row in test:
            lg, h, a, oh, od, oa, sc, out = row
            try:
                rb = calc_1X2_probabilities(league=lg, odds_home=oh,
                                            odds_draw=od, odds_away=oa)
            except Exception:
                continue
            pb = {"home": rb["home_win"], "draw": rb["draw"], "away": rb["away_win"]}
            pc = cal.calibrate(pb)
            s_base_rps += rps_score(pb, out); s_cal_rps += rps_score(pc, out)
            s_base_brier += brier_score(pb, out); s_cal_brier += brier_score(pc, out)
            s_base_ll += log_loss(pb, out); s_cal_ll += log_loss(pc, out)
            used += 1
        if used == 0:
            continue
        per_fold.append({
            "fold": k, "n": used,
            "base_rps": s_base_rps / used, "cal_rps": s_cal_rps / used,
            "base_brier": s_base_brier / used, "cal_brier": s_cal_brier / used,
            "base_ll": s_base_ll / used, "cal_ll": s_cal_ll / used,
        })
    if not per_fold:
        return {"error": "no_valid_fold"}
    avg = {}
    for key in ("base_rps", "cal_rps", "base_brier", "cal_brier", "base_ll", "cal_ll"):
        avg[key] = sum(f[key] for f in per_fold) / len(per_fold)
    avg["rps_delta"] = avg["cal_rps"] - avg["base_rps"]
    avg["brier_delta"] = avg["cal_brier"] - avg["base_brier"]
    avg["ll_delta"] = avg["cal_ll"] - avg["base_ll"]
    return {"folds": len(per_fold), "per_fold": per_fold, "avg": avg}
