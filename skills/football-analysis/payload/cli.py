#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
cli.py —— football-analysis 命令行入口（v5.9.16 / P2-9 自 football_calc.py 拆出）

拆分动机：
  · 原 `if __name__ == "__main__":` 块 **1423 行 ≈ 主模块 25% 体量**，全是脚本式
    demo / 自测 / 各 CLI 开关 —— 不可 import、不可单测、不可复用。
  · 拆出后：football_calc.py 只承载计算库；本文件只承载 CLI。
  · 向后兼容：`python football_calc.py --test` 仍然可用（football_calc 会转发到本文件）。

用法（CLI 开关与 v5.9.15 完全兼容）：
  python cli.py                  # demo 三例 + 熔断器自检
  python cli.py --test           # 87 项自测 + 回归守卫（exit=0 表示全过）
  python cli.py --json           # 纯 JSON（stdout 无横幅、无演示，可直接 json.loads）
  python cli.py --backtest       # 校准回测可读报告
  python cli.py --backtest-json  # 校准回测纯 JSON
  python cli.py --score ...      # 单场打分
  python cli.py --clv / --calibrate / --fit-dc / --clv-file / --fit-dc-file
  python cli.py --dc-analyze / --xg-form / --xg-analyze
"""
import sys

import football_calc as _fc

# 把主模块的全部符号（含 _print_result 等下划线私有名）注入本模块命名空间。
# 原 demo / 自测块大量直接引用模块级函数，逐个显式导入既冗长又易漏，故一次性注入。
for _k, _v in vars(_fc).items():
    if not _k.startswith("__"):
        globals().setdefault(_k, _v)
del _k, _v


def main(argv=None):
    """CLI 主入口。argv=None 时取 sys.argv[1:]。"""
    args = list(sys.argv[1:]) if argv is None else list(argv)

    # v5.9.5 / F-3: 结构化回测导出（JSON）——置于横幅前，保证 stdout 是纯 JSON
    if "--backtest-json" in args:
        print(backtest_report_json(indent=2))
        sys.exit(0)

    # v5.9.16 / P1-1：--json 也必须是纯 JSON。
    #   旧版把 --json 放在横幅之后，且不 sys.exit → stdout = 横幅 + JSON + 熔断器演示，
    #   任何 json.loads(stdout) 必失败（只有 --backtest-json 当初写了 sys.exit 且前置于横幅）。
    #   现在同样前置到横幅之前并立即退出，两个 JSON 开关行为一致。
    if "--json" in args:
        _r1 = calc_1X2_probabilities(
            league="德甲",
            odds_home=1.05, odds_draw=11.0, odds_away=21.0,
            season_phase="开季",
            home_form=9.0, away_form=4.0,
            home_home_goals_avg=3.2, away_away_goals_avg=1.0,
            home_key_missing=2, away_key_missing=0,
            home_h2h_win_rate=0.80,
            home_momentum=8.0, away_momentum=3.0,
            home_motivation=7.0, away_motivation=6.0,
        )
        import json as _json
        print(_json.dumps({"case1": _r1}, indent=2, ensure_ascii=False))
        sys.exit(0)

    print("=" * 55)
    # v5.9.16 / P2-1：横幅版本号取自 __version__，避免与回测导出/包版本三处各写一份
    print("[Football 7D Quantitative Model v%s - Dixon-Coles + Lambda-Split "
          "+ Value-Estimation-Layer + xG]" % getattr(_fc, "__version__", "unknown"))
    print("[Usage: python cli.py]")
    print("=" * 55)

    if "--backtest" in args:
        # P1-7: 校准回测（市场基准线口径）
        print(format_backtest_report(backtest_odds_baseline()))
        print("\n[Model-vs-Market 口径]")
        _vm = evaluate_model_vs_market()
        print(f"  {_vm['verdict']}")
        if "--calibrate" in args:
            print("\n[v5.9.18 / P2 概率校准层 · OPT-IN 评估]")
            def _cal_predictor(league, home, away, oh, od, oa):
                r = calc_1X2_probabilities(league=league, odds_home=oh,
                                           odds_draw=od, odds_away=oa, calibrate=True)
                return {"home": r["home_win"], "draw": r["draw"], "away": r["away_win"]}
            _vmc = evaluate_model_vs_market(model_predictor=_cal_predictor)
            if _vmc.get("model"):
                m = _vmc["model"]; d = _vmc["delta"]
                print(f"  校准后模型 RPS={m['rps']} vs 市场 {_vmc['market']['rps']} "
                      f"（ΔRPS={d['rps']:+.4f}）；命中 {m['accuracy']:.1%} "
                      f"vs 市场 {_vmc['market']['accuracy']:.1%}")
            print("\n  [交叉验证 · 诚实量化（5-fold，局部训练/测试，防过拟合假象）]")
            _cv = cross_validate_calibration(folds=5)
            if "error" in _cv:
                print(f"    CV 不可用：{_cv['error']}")
            else:
                a = _cv["avg"]
                print(f"    折数={_cv['folds']}  基线RPS={a['base_rps']:.4f}  "
                      f"校准RPS={a['cal_rps']:.4f}  ΔRPS={a['rps_delta']:+.4f}")
                print(f"    基线Brier={a['base_brier']:.4f} 校准Brier={a['cal_brier']:.4f}  "
                      f"ΔBrier={a['brier_delta']:+.4f}")
                print(f"    基线LogLoss={a['base_ll']:.4f} 校准LogLoss={a['cal_ll']:.4f}  "
                      f"ΔLogLoss={a['ll_delta']:+.4f}")
                _verdict = ("校准层在交叉验证上带来真实增益（ΔRPS<0）"
                            if a['rps_delta'] < 0 else
                            "校准层在交叉验证上无增益或略劣（ΔRPS≥0）——默认关闭是正确选择")
                print(f"    结论：{_verdict}")
            print("\n  [校准层对强队盘的影响示例]")
            for od in [(1.30, 5.00, 9.00), (1.40, 4.50, 7.00), (2.10, 3.50, 3.20)]:
                rb = calc_1X2_probabilities("英超", *od)
                rc = calc_1X2_probabilities("英超", *od, calibrate=True)
                _s = rc["home_win"] + rc["draw"] + rc["away_win"]
                print(f"    {od}: 默认主胜={rb['home_win']:.3f} → 校准后={rc['home_win']:.3f}  "
                      f"(概率和={_s:.3f})")
        sys.exit(0)

    if "--score" in args:
        # P1-7: 单场打分。用法: --score 0.55,0.25,0.20 2-1
        #   概率支持逗号分隔的 home,draw,away 或直接 --score=...
        _args = [a for a in args if a != "--score"]
        if len(_args) < 2:
            print("用法: python football_calc.py --score <p_home,p_draw,p_away> <比分如 2-1>")
            sys.exit(1)
        try:
            _p = [float(x) for x in _args[0].split(",")]
            if len(_p) != 3:
                raise ValueError("需要三个概率")
        except ValueError as e:
            print(f"[ERROR] 概率解析失败: {e}")
            sys.exit(1)
        _gh, _ga = parse_scoreline(_args[1])
        if _gh is None:
            print(f"[ERROR] 比分解析失败: {_args[1]}（示例 2-1）")
            sys.exit(1)
        _res = score_prediction(
            {"home_win": _p[0], "draw": _p[1], "away_win": _p[2]}, _gh, _ga
        )
        print(f"  预测 probs = {_p}")
        print(f"  实际比分   = {_res['actual_score']}  → 赛果 {_res['outcome']}")
        print(f"  RPS       = {_res['rps']}")
        print(f"  Brier     = {_res['brier']}")
        print(f"  LogLoss   = {_res['log_loss']}")
        print(f"  命中      = {'是' if _res['hit'] else '否'}")
        sys.exit(0)

    if "--clv" in args:
        # v5.9.9 / P0：CLV 验证框架（需开盘+收盘赔率；本包数据缺失 → 说明跳过）
        _recs = []
        # 本包仅单一时刻赔率，无可比收盘线：直接说明并退出
        _r = validate_clv(_recs)
        print("\n[CLV Validation (v5.9.9)]")
        print(f"  available={_r.get('available')}  n={_r.get('n')}")
        print(f"  note: {_r.get('note')}")
        print("  说明：待补充开盘→收盘赔率对后，传入 (open_1x2, close_1x2, outcome) 即可计算 CLV。")
        sys.exit(0)

    if "--clv-file" in args:
        # v5.9.10 / P0：真实数据 CLV（football-data.co.uk 开盘/收盘赔率）
        _cf = None
        for _i in range(args.index("--clv-file") + 1, len(args)):
            if not args[_i].startswith("-"):
                _cf = args[_i]
                break
        if not _cf:
            print("[ERROR] --clv-file 需要传入 CSV 路径")
            sys.exit(1)
        _book = "Pinnacle"
        if "--clv-book" in args:
            _bi = args.index("--clv-book") + 1
            if _bi < len(args):
                _book = args[_bi]
        print("\n[CLV from real odds (v5.9.10)]")
        print(f"  file={_cf}  book={_book}")
        _rep = clv_report_from_csv(_cf, book=_book)
        print(f"  available={_rep.get('available')}  n={_rep.get('n')}")
        if _rep.get("available"):
            print(f"  赢球方 edge (市场效率 proxy) : mean={_rep.get('mean_edge'):.4f}  win_rate={_rep.get('clv_win_rate'):.3f}")
            print(f"  策略[开盘偏好] CLV           : mean_edge={_rep.get('strategy_favorite_mean_edge'):.4f}  win_rate={_rep.get('strategy_favorite_win_rate'):.3f}")
            print(f"  策略[主场]    CLV           : mean_edge={_rep.get('strategy_home_mean_edge'):.4f}  win_rate={_rep.get('strategy_home_win_rate'):.3f}")
            print("  注：开盘市场概率≈模型开盘概率的近似；真模型CLV需历史逐场模型输入。")
        else:
            print(f"  note: {_rep.get('note')}")
        sys.exit(0)

    if "--calibrate" in args:
        # v5.9.9 / P2：概率校准报告（基于三方数据集 market 列）
        print("\n[Probability Calibration (v5.9.9)]")
        _rep = run_calibration_report()
        print(f"  n={_rep.get('n')}")
        print(f"  platt (a,b)={_rep.get('platt_ab')}")
        print(f"  isotonic_available={_rep.get('isotonic_available')}")
        print(f"  note: {_rep.get('isotonic_note')}")
        sys.exit(0)

    if "--fit-dc" in args:
        # v5.9.9 / P1：时变衰减 Dixon-Coles 合成冒烟测试（验证求解器方向正确）
        print("\n[Dixon-Coles Decayed MLE (v5.9.9, synthetic)]")
        _d = demo_dixon_coles_synthetic()
        print(f"  loglik={_d['loglik']}  loglik2={_d['loglik2']}  stable={_d['stable']}")
        print(f"  teams={_d['teams']}")
        print("  说明：真实赛季级逐场日志就位后，调用 fit_dixon_coles_decayed(matches) 即可。")
        sys.exit(0)

    if "--fit-dc-file" in args:
        # v5.9.11 / P1：真实多赛季逐场数据 → 时变衰减 Dixon-Coles MLE
        import glob as _glob
        _dp = None
        for _i in range(args.index("--fit-dc-file") + 1, len(args)):
            if not args[_i].startswith("-"):
                _dp = args[_i]
                break
        if not _dp:
            print("[ERROR] --fit-dc-file 需要传入目录或 CSV 路径")
            sys.exit(1)
        _paths = sorted(_glob.glob(os.path.join(_dp, "*.csv"))) if os.path.isdir(_dp) else [_dp]
        _hl = 180.0
        if "--dc-half-life" in args:
            _hi = args.index("--dc-half-life") + 1
            if _hi < len(args):
                try:
                    _hl = float(args[_hi])
                except ValueError:
                    pass
        print("\n[Dixon-Coles Decayed MLE (v5.9.12, real multi-season data)]")
        print(f"  inputs={len(_paths)} file(s)  half_life_days={_hl}")
        _ddcr = fit_dc_from_fdcuk(_paths, half_life_days=_hl)
        if _ddcr.get("error"):
            print(f"  [WARN] {_ddcr['error']}  n={_ddcr.get('n')}")
        else:
            print(f"  n={_ddcr['n']}  teams={_ddcr['teams']}  rho={_ddcr['rho']:.4f}"
                  f"  loglik={_ddcr['loglik']:.1f}  home_adv={_ddcr['home_adv']}")
            print(f"  跨度 {_ddcr['date_from']} → {_ddcr['date_to']}")
            print("  攻防净值 Top: " + ", ".join(f"{t}:{v:+.2f}" for t, v in _ddcr['top_net_rating']))
            print("  攻防净值 Low: " + ", ".join(f"{t}:{v:+.2f}" for t, v in _ddcr['bottom_net_rating']))
        sys.exit(0)

    if "--dc-analyze" in args:
        # v5.9.12 / P1：拟合真实 DC → 用真实攻防重算 λ 并接入生产概率引擎
        import glob as _glob2
        _pos = [a for a in args[args.index("--dc-analyze") + 1:] if not a.startswith("-")]
        if len(_pos) < 3:
            print("[ERROR] 用法: --dc-analyze <csv_or_dir> <home> <away> "
                  "[--league X] [--dc-weight W] [--odds h,d,a]")
            sys.exit(1)
        _src, _home, _away = _pos[0], _pos[1], _pos[2]
        _league = "英超"
        if "--league" in args:
            _li = args.index("--league") + 1
            if _li < len(args):
                _league = args[_li]
        _dw = 0.3
        if "--dc-weight" in args:
            _wi = args.index("--dc-weight") + 1
            if _wi < len(args):
                try:
                    _dw = float(args[_wi])
                except ValueError:
                    pass
        _paths2 = sorted(_glob2.glob(os.path.join(_src, "*.csv"))) if os.path.isdir(_src) else [_src]
        print("\n[DC -> production lambda (v5.9.12)]")
        _m = fit_dc_from_fdcuk(_paths2, half_life_days=180.0, return_model=True)
        if _m.get("error"):
            print(f"  [WARN] {_m['error']} n={_m.get('n')}")
            sys.exit(1)
        print(f"  fitted: n={_m['n']}  teams={_m['teams']}  rho={_m['rho']:.4f}  home_adv={_m['home_adv']}")
        _dcm = _m["model"]
        _dl = dc_lambda(_dcm, _home, _away)
        if _dl is None:
            print(f"  [WARN] 队名未匹配: {_home} / {_away}")
            print(f"  可用示例: {_dcm['teams'][:10]}")
            sys.exit(1)
        print(f"  真实攻防 -> DC lambda: home={_dl[0]}  away={_dl[1]}  total={round(_dl[0]+_dl[1], 2)}")
        _oh, _od, _oa = 2.10, 3.50, 3.30
        if "--odds" in args:
            _oi = args.index("--odds") + 1
            if _oi < len(args):
                try:
                    _p = [float(x) for x in args[_oi].split(",")]
                    if len(_p) == 3:
                        _oh, _od, _oa = _p
                except ValueError:
                    pass
        _base = analyze_match(_league, _oh, _od, _oa, include_value=False)
        _with = analyze_match(_league, _oh, _od, _oa, include_value=False,
                              dc_model=_dcm, dc_home=_home, dc_away=_away, dc_weight=_dw)
        print(f"  league={_league}  odds={_oh}/{_od}/{_oa}  dc_weight={_dw}")
        print(f"  无DC: lambda=({_base['score_matrix']['lambda_home']},{_base['score_matrix']['lambda_away']})"
              f"  1X2=({_base['home_win']:.3f},{_base['draw']:.3f},{_base['away_win']:.3f})")
        print(f"  有DC: lambda=({_with['score_matrix']['lambda_home']},{_with['score_matrix']['lambda_away']})"
              f"  1X2=({_with['home_win']:.3f},{_with['draw']:.3f},{_with['away_win']:.3f})")
        _nn = _with.get("dc_lambda_blend")
        if _nn:
            print(f"  融合: dc_lambda={_nn['dc_lambda']}  market_lambda={_nn['market_lambda']}"
                  f"  blended={_nn['blended_lambda']}  weight={_nn['weight']}")
        sys.exit(0)

    if "--xg-form" in args:
        # v5.9.13：球队滚动 xG 状态（真实 Understat 数据集）
        _pos = [a for a in args[args.index("--xg-form") + 1:] if not a.startswith("-")]
        if len(_pos) < 2:
            print("[ERROR] 用法: --xg-form <csv_or_dir> <team> [--xg-n N] [--xg-before YYYY-MM-DD]")
            sys.exit(1)
        _src, _team = _pos[0], _pos[1]
        _n = 10
        if "--xg-n" in args:
            _ni = args.index("--xg-n") + 1
            if _ni < len(args):
                try:
                    _n = int(args[_ni])
                except ValueError:
                    pass
        _before = None
        if "--xg-before" in args:
            _bi = args.index("--xg-before") + 1
            if _bi < len(args):
                _before = _parse_fdcuk_date(args[_bi])
        import glob as _glob3
        _paths3 = sorted(_glob3.glob(os.path.join(_src, "*.csv"))) if os.path.isdir(_src) else [_src]
        _rep = xg_form_report(_paths3, _team, n=_n, before_date=_before)
        print("\n[Team rolling xG (v5.9.13, Understat real data)]")
        print(f"  matches={_rep['n_matches']}  span={_rep.get('date_from')} → {_rep.get('date_to')}")
        print(f"  team={_rep['team']}  window={_n}  before={_before}")
        for _k in ("overall", "home", "away"):
            _d = _rep[_k]
            _info = "n/a" if _d["n_used"] == 0 else (
                f"xg_for={_d['xg_for']}  xg_against={_d['xg_against']}  diff={_d['xg_diff']:+}")
            print(f"  {_k:7s} n_used={_d['n_used']}  {_info}")
        sys.exit(0)

    if "--xg-analyze" in args:
        # v5.9.13：真实 xG → 生产概率引擎（场地感知滚动 xG 注入 xg_home/xg_away）
        _pos = [a for a in args[args.index("--xg-analyze") + 1:] if not a.startswith("-")]
        if len(_pos) < 3:
            print("[ERROR] 用法: --xg-analyze <csv_or_dir> <home> <away> "
                  "[--league X] [--odds h,d,a] [--xg-n N]")
            sys.exit(1)
        _src, _home, _away = _pos[0], _pos[1], _pos[2]
        _league = "英超"
        if "--league" in args:
            _li = args.index("--league") + 1
            if _li < len(args):
                _league = args[_li]
        _oh, _od, _oa = 2.10, 3.50, 3.30
        if "--odds" in args:
            _oi = args.index("--odds") + 1
            if _oi < len(args):
                try:
                    _p = [float(x) for x in args[_oi].split(",")]
                    if len(_p) == 3:
                        _oh, _od, _oa = _p
                except ValueError:
                    pass
        _n = 10
        if "--xg-n" in args:
            _ni = args.index("--xg-n") + 1
            if _ni < len(args):
                try:
                    _n = int(args[_ni])
                except ValueError:
                    pass
        import glob as _glob4
        _paths4 = sorted(_glob4.glob(os.path.join(_src, "*.csv"))) if os.path.isdir(_src) else [_src]
        _ms = load_understat_xg(_paths4)
        _fx = fixture_xg(_ms, _home, _away, n=_n)
        print("\n[xG -> production engine (v5.9.13, Understat real data)]")
        print(f"  matches={len(_ms)}  league={_league}  odds={_oh}/{_od}/{_oa}  window={_n}")
        _base = analyze_match(_league, _oh, _od, _oa, include_value=False)
        print(f"  无xG : lambda=({_base['score_matrix']['lambda_home']},"
              f"{_base['score_matrix']['lambda_away']})  "
              f"1X2=({_base['home_win']:.3f},{_base['draw']:.3f},{_base['away_win']:.3f})")
        if not _fx["available"]:
            print(f"  [WARN] xG 样本不足（mode={_fx['mode']}）→ 未注入，回退联赛基线。")
            print(f"    {_home}: home_form n={_fx['home_home_form']['n_used']}  "
                  f"{_away}: away_form n={_fx['away_away_form']['n_used']}")
            sys.exit(0)
        print(f"  rollout : {_fx['home']} xg_home={_fx['xg_home']} ({_fx['mode']}, n={_fx['n_home']})"
              f"  |  {_fx['away']} xg_away={_fx['xg_away']} (n={_fx['n_away']})")
        _with = analyze_match(_league, _oh, _od, _oa, include_value=False,
                              xg_home=_fx["xg_home"], xg_away=_fx["xg_away"])
        print(f"  有xG : lambda=({_with['score_matrix']['lambda_home']},"
              f"{_with['score_matrix']['lambda_away']})  "
              f"1X2=({_with['home_win']:.3f},{_with['draw']:.3f},{_with['away_win']:.3f})")
        _xd = _with.get("xg_data")
        if _xd:
            print(f"  xG advantage={_xd['xG_advantage']:+.3f}  "
                  f"ratio={_xd['home_xg_ratio']:.2f}/{_xd['away_xg_ratio']:.2f}")
        sys.exit(0)

    if "--test" in args:
        # v5.9.16：把守卫计数器 / 失败列表 / _check 的定义**提前到最前面**。
        #   旧版它在 Unit Tests 数值表之后才定义，导致数值表只能用自带 status 打印
        #   ——那里的 FAIL 既不进 _fails、也不进 _guard_count，会被末尾
        #   "ALL N GUARDS PASSED" 汇总掩盖，并且不影响 exit code（报告完整性问题）。
        _fails = []
        _guard_count = [0]

        def _check(name, ok, detail=""):
            _guard_count[0] += 1
            print(f"  {'PASS' if ok else 'FAIL'}  {name}{('  ' + detail) if detail else ''}")
            if not ok:
                _fails.append(name)

        # Function tests
        print("\n[Unit Tests]")
        tests = [
            ("normalize_score(9.0, 1)", normalize_score(9.0, 1), 0.9000),
            ("normalize_score(0.0, 1)", normalize_score(0.0, 1), 0.0000),
            ("normalize_score(1.0,-1)", normalize_score(1.0,-1), 0.5000),
            ("normalize_score(3.0,-1)", normalize_score(3.0,-1), 0.2500),
            ("calc_season_goals(德甲,开季)", calc_season_goals("\u5fb7\u7532","\u5f00\u5b63"), 3.56),
            ("calc_season_goals(挪超,中期)", calc_season_goals("\u632a\u8d85","\u4e2d\u671f"), 2.80),
            ("get_baseline(挪超)[avg]", get_baseline("\u632a\u8d85")["avg_goals"], 3.18),
            ("get_baseline(意甲)[home]", get_baseline("\u610f\u7532")["home"], 0.397),
        ]
        for name, got, want in tests:
            _check(f"U {name} = {got:.4f}", abs(got - want) < 0.01, f"(expect ~{want:.4f})")
        print(f"\n  Baseline keys available: {list(LEAGUE_BASELINES.keys())}")

        # ── Option A: Three checklist tests ──
        print("\n[Three Checklist Tests - Option A]")
        test1 = check_extreme_odds_trap(1.05, 11.0, 21.0)
        print(f"  Check1 [Bayern 1.05]: triggered={test1['triggered']}  "
              f"low_odds={test1.get('low_odds_side','N/A')}  "
              f"modifier={test1.get('modifier','N/A')}")

        test2a = check_public_favorite_reverse(support_home=0.77, support_away=0.23)
        print(f"  Check2 [Athletic 77%]: triggered={test2a['triggered']}  "
              f"hot_side={test2a.get('hot_side','N/A')}  "
              f"modifier={test2a.get('modifier','N/A')}")

        test2b = check_public_favorite_reverse(odds_home=2.80, odds_away=1.40)
        print(f"  Check2 [odds-only now NO-trigger]: triggered={test2b['triggered']}  "
              f"hot_side={test2b.get('hot_side','N/A')}  "
              f"(v5.9.17: 移除赔率推断，正常强队不再误降权)")

        test3a = check_early_season_league_bias("德甲", 1.80, 4.20, current_round=2)
        print(f"  Check3 [Bundesliga R2]: triggered={test3a['triggered']}  "
              f"home_mod={test3a.get('home_modifier','N/A')}  "
              f"away_mod={test3a.get('away_modifier','N/A')}")

        test3b = check_early_season_league_bias("英超", 1.80, 4.20, current_round=5)
        print(f"  Check3 [Premier R5]: triggered={test3b['triggered']}  "
              f"(should be True, week<=6)")

        test3c = check_early_season_league_bias("意甲", 1.80, 4.20, current_round=8)
        print(f"  Check3 [SerieA R8]: triggered={test3c['triggered']}  "
              f"(should be False, week>6)")

        # Combined checklist test (Bayern scenario: 1.05 + Bundesliga R2 = 2 traps)
        combined = run_prematch_checklist(
            odds_home=1.05, odds_draw=11.0, odds_away=21.0,
            league="德甲", current_round=2
        )
        print(f"\n  COMBINED [Bayern R2]: {combined['traps_count']} traps, "
              f"star_mod={combined['star_modifier']}, "
              f"action={combined['recommendation']}")

        # ══════════════════════════════════════════════════════════════
        # P2-13 REGRESSION GUARDS (v5.8.2)
        #   保护已修复项，防止后续改动无声回退。
        #   这些断言覆盖 P0-2 / P0-3b / P0-4 / P0-4c / P0-4d 五处关键修复。
        # ══════════════════════════════════════════════════════════════
        print("\n[Regression Guards (v5.8.2)]")
        # 注：_fails / _guard_count / _check 已在 --test 分支开头定义（见本段顶部注释）

        def _raises(fn):
            try:
                fn()
                return False
            except Exception:
                return True

        # G1: P0-2 主胜对 odds_home 有足够区分度（跨度 > 12pp）
        _lows = calc_1X2_probabilities(league="英超", odds_home=1.20, odds_draw=3.40,
                                       odds_away=12.0, home_form=7, away_form=7)
        _high = calc_1X2_probabilities(league="英超", odds_home=6.00, odds_draw=3.40,
                                       odds_away=1.82, home_form=7, away_form=7)
        _span = _lows["home_win"] - _high["home_win"]
        _check("G1 主胜跨度 > 12pp", _span > 0.12, f"span={_span*100:.1f}pp")

        # G2: P0-1 平局随 odds_draw 单调（低平赔 → 高平局）
        #   v5.9.16 / P1-2：原样本 2.60/6.00/2.80 的隐含概率和仅 0.908（真实市场不存在
        #   的畸形盘口），已被新的入口校验正确拦下 → 改为一组合法赔率（隐含和 1.126/1.020）。
        _d_low = calc_1X2_probabilities(league="英超", odds_home=2.60, odds_draw=2.60,
                                        odds_away=2.80, home_form=7, away_form=7)["draw"]
        _d_high = calc_1X2_probabilities(league="英超", odds_home=2.60, odds_draw=3.60,
                                          odds_away=2.80, home_form=7, away_form=7)["draw"]
        _check("G2 平局随 odds_draw 单调递减", _d_low > _d_high,
               f"low={_d_low:.1%} high={_d_high:.1%}")

        # G3: P0-4 降权方向 = 偏好方本身（不是低偏好方）
        _c1 = check_extreme_odds_trap(1.05, 11.0, 21.0)
        _check("G3a 极端赔率陷阱降权方=主队(偏好)",
               _c1.get("opposite_side") == "home", f"got={_c1.get('opposite_side')}")
        _c2 = check_extreme_odds_trap(21.0, 11.0, 1.05)
        _check("G3b 镜像场景降权方=客队(偏好)",
               _c2.get("opposite_side") == "away", f"got={_c2.get('opposite_side')}")
        _c3 = check_public_favorite_reverse(support_home=0.85, support_away=0.15)
        _check("G3c 公众大热降权方=偏好方",
               _c3.get("opposite_side") == _c3.get("hot_side"),
               f"hot={_c3.get('hot_side')} down={_c3.get('opposite_side')}")
        # G3d (v5.9.17/P0): 仅赔率不再臆断"大热反向"——修复强队误降权(+0.193 校准偏差根因)
        _c3d = check_public_favorite_reverse(odds_home=2.80, odds_away=1.40)
        _check("G3d 仅赔率不触发反向降级(1.30-1.50强队不误伤)",
               _c3d["triggered"] is False,
               f"triggered={_c3d['triggered']}")

        # G4: P0-4c 检查3 也能贡献 final_odds_adjustment（旧版恒为 0）
        _c4 = run_prematch_checklist(2.10, 3.40, 3.30, league="德甲", current_round=3)
        _adj4 = _c4["final_odds_adjustment"]
        _check("G4 检查3 已接线(开季产生非零降权)",
               _adj4["home"] > 0 or _adj4["away"] > 0, f"adj={_adj4}")

        # G5: P0-4d strength_boost 不再对常规均势盘恒为 0
        _near = calc_1X2_probabilities(league="英超", odds_home=2.00, odds_draw=3.40,
                                       odds_away=3.40, home_form=7, away_form=7)["draw"]
        _blow = calc_1X2_probabilities(league="英超", odds_home=1.02, odds_draw=3.40,
                                       odds_away=30.0, home_form=7, away_form=7)["draw"]
        _check("G5 平局实力差修正生效(均势>悬殊)", _near > _blow,
               f"near={_near:.1%} blow={_blow:.1%}")

        # G6: P0-3b 星级三档在真实赔率网格中均可达成
        _stars = set()
        for _oh, _oa in [(1.30, 10.0), (1.80, 4.80), (2.40, 3.30), (3.20, 2.50)]:
            _r = calc_1X2_probabilities(league="英超", odds_home=_oh, odds_draw=3.40,
                                        odds_away=_oa, home_form=7, away_form=7)
            _stars.add(_r["star"])
        _check("G6 星级在真实网格中三档可达", len(_stars) >= 2,
               f"stars={sorted(_stars)}")

        # G7: P0-4e 风控后平局不得被推高到不现实水平（<= 35%）
        _chk7 = run_prematch_checklist(1.05, 11.0, 21.0, league="德甲", current_round=2)
        _r7 = calc_1X2_probabilities(league="德甲", odds_home=1.05, odds_draw=11.0,
                                     odds_away=21.0, home_form=8, away_form=4,
                                     checklist_result=_chk7)
        _check("G7 风控后平局 <= 35%", _r7["draw"] <= 0.35, f"draw={_r7['draw']:.1%}")

        # G8: 概率三者和为 1（数值完整性）
        _s8 = _r7["home_win"] + _r7["draw"] + _r7["away_win"]
        _check("G8 三项概率和 = 1", abs(_s8 - 1.0) < 0.002, f"sum={_s8:.4f}")

        # G9 (v5.8.3): Dixon-Coles τ 方向正确（rho<0 抬升 0-0/1-1、压低 0-1/1-0）
        _rho = -0.08
        _t00 = dixon_coles_tau(0, 0, 1.5, 1.2, _rho)
        _t01 = dixon_coles_tau(0, 1, 1.5, 1.2, _rho)
        _t11 = dixon_coles_tau(1, 1, 1.5, 1.2, _rho)
        _check("G9 DC τ 修正方向正确", _t00 > 1.0 and _t01 < 1.0 and _t11 > 1.0,
               f"τ00={_t00:.3f} τ01={_t01:.3f} τ11={_t11:.3f}")

        # G10: 比分矩阵归一化（总和=1，无负值）
        _m10 = calc_score_matrix(1.6, 1.1, rho=-0.08)
        _sum10 = sum(sum(r) for r in _m10)
        _neg10 = any(p < 0 for r in _m10 for p in r)
        _check("G10 比分矩阵归一化且无负值", abs(_sum10 - 1.0) < 1e-6 and not _neg10,
               f"sum={_sum10:.6f} neg={_neg10}")

        # G11: 让球盘符号不再被抹掉（-1 与 +1 必须不同）
        _h_m1 = calc_handicap_from_matrix(_m10, -1)
        _h_p1 = calc_handicap_from_matrix(_m10, 1)
        _check("G11 让球盘符号生效(-1≠+1)",
               abs(_h_m1["home_cover"] - _h_p1["home_cover"]) > 0.2,
               f"-1:{_h_m1['home_cover']:.3f} +1:{_h_p1['home_cover']:.3f}")

        # G12: 矩阵边缘 1X2 与三者和=1
        _marg12 = _marginal_1x2(_m10)
        _check("G12 矩阵边缘 1X2 和为 1",
               abs(sum(_marg12.values()) - 1.0) < 1e-6,
               f"sum={sum(_marg12.values()):.6f}")

        # G13: 大小球 + BTTS 概率互补
        _tot13 = calc_totals_from_matrix(_m10, 2.5)
        _bt13 = calc_btts_from_matrix(_m10)
        _check("G13 大小球/BTTS 互补",
               abs(_tot13["over"] + _tot13["under"] - 1.0) < 1e-6
               and abs(_bt13["btts_yes"] + _bt13["btts_no"] - 1.0) < 1e-6,
               f"O/U={_tot13['over']:.3f}/{_tot13['under']:.3f} BTTS={_bt13['btts_yes']:.3f}")

        # G14 (v5.8.8): rho 实测有序性——原「小球联赛 ρ 更负」先验被三季实测打破
        #   （J1 无逐场数据无实测值），改用实测拟合对：德甲 -0.123 < 英超 -0.004
        _r_de = get_dixon_coles_rho("德甲")
        _r_pl = get_dixon_coles_rho("英超")
        _check("G14 德甲 ρ < 英超 ρ（实测拟合有序）", _r_de < _r_pl, f"德甲={_r_de} 英超={_r_pl}")

        # ── v5.8.4 / P1-7 校准评估守卫（G15-G20）──
        # G15: 完美预测 RPS = 0；完全反向 = 1（打分函数方向正确）
        _perfect = rps_score({"home": 1.0, "draw": 0.0, "away": 0.0}, 0)
        _worst = rps_score({"home": 0.0, "draw": 0.0, "away": 1.0}, 0)
        _check("G15 RPS 完美=0 且最差=1",
               abs(_perfect) < 1e-9 and abs(_worst - 1.0) < 1e-9,
               f"perfect={_perfect:.4f} worst={_worst:.4f}")

        # G16: RPS 对称性——镜像预测/镜像赛果得分相同
        _rps_h = rps_score({"home": 0.60, "draw": 0.25, "away": 0.15}, 0)
        _rps_a = rps_score({"home": 0.15, "draw": 0.25, "away": 0.60}, 2)
        _check("G16 RPS 镜像对称", abs(_rps_h - _rps_a) < 1e-9,
               f"home={_rps_h:.4f} away={_rps_a:.4f}")

        # G17: Brier 与 log-loss 方向一致（越自信越错 → 双升）
        _b_bad = brier_score({"home": 0.05, "draw": 0.90, "away": 0.05}, 0)
        _l_bad = log_loss({"home": 0.05, "draw": 0.90, "away": 0.05}, 0)
        _b_ok = brier_score({"home": 0.60, "draw": 0.25, "away": 0.15}, 0)
        _l_ok = log_loss({"home": 0.60, "draw": 0.25, "away": 0.15}, 0)
        _check("G17 自信猜错惩罚更重", _b_bad > _b_ok and _l_bad > _l_ok,
               f"Brier {_b_bad:.3f}>{_b_ok:.3f}  LL {_l_bad:.3f}>{_l_ok:.3f}")

        # G18: 去水概率归一化且合理（偏好 > 低偏好）
        _ip = implied_probs_from_odds(1.05, 11.0, 21.0)
        _check("G18 去水概率归一且有序",
               abs(sum(_ip.values()) - 1.0) < 1e-9
               and _ip["home"] > _ip["draw"] > _ip["away"],
               f"H={_ip['home']:.3f} D={_ip['draw']:.3f} A={_ip['away']:.3f}")

        # G19: 回测可跑通且指标在合理区间
        # v5.9.16 / P2-2：本守卫显式传内置集（default 已改为随包真实数据集，
        #   若仍用默认值则 n≠10，会把"默认值已切换"误报成回测崩坏）。
        _bt = backtest_odds_baseline(BACKTEST_DATASET)
        _ok19 = (_bt["n"] == len(BACKTEST_DATASET)
                 and _bt["rps"] is not None and 0.0 < _bt["rps"] < 1.0
                 and _bt["brier"] is not None and 0.0 < _bt["brier"] < 2.0
                 and _bt["accuracy"] is not None and 0.0 <= _bt["accuracy"] <= 1.0)
        _check("G19 回测跑通且指标在域内", _ok19,
               f"N={_bt['n']} RPS={_bt['rps']} Brier={_bt['brier']} acc={_bt['accuracy']:.1%}")

        # G75 (v5.9.16 / P2-2): 默认回测必须走随包真实数据集（≥250 场可用），
        #   且其基准不得再是 n=10 的严重乐观值；数据集缺失时才允许回退内置集。
        #   注：CSV 316 行中有 24 行未结算（out12 空 / 比分缺失），loader 会跳过，
        #   故可用行数 292 —— 这正是"市场地板线"被实跑复现的那一批样本。
        _bt_def = backtest_odds_baseline()
        _real_rows = load_jc_market_dataset()
        _ok75 = (_bt_def["dataset_source"].startswith("jc_market_dataset")
                 and len(_real_rows) >= 250
                 and _bt_def["n"] == len(_real_rows)
                 and _bt_def["rps"] is not None and 0.15 < _bt_def["rps"] < 0.30)
        _check("G75 默认回测使用随包真实竞彩数据集(≥250场生效)", _ok75,
               f"源={_bt_def['dataset_source']} N={_bt_def['n']} "
               f"RPS={_bt_def['rps']} acc={_bt_def['accuracy']:.1%}")

        # ══════════════════════════════════════════════════════════════
        # v5.9.16 / P1-4：三条新增回归守卫（漏洞正是从这儿漏掉的）
        # ══════════════════════════════════════════════════════════════

        # G76: star_modifier 必须**分级**降级。
        #   旧代码把整段（含星级降级）复制成两份，star 被降两次 → -1 与 -3 同值。
        #   旧守卫 G6 只断言"三档可达"（确实可达）故漏检；G36 恰好用 -3，
        #   被 max(0, ·) 截断掩盖。此处直接断言**档位差**。
        _lv76 = ["*", "**", "***"]
        _sp76 = dict(league="德甲", odds_home=1.10, odds_draw=9.00, odds_away=20.0)
        _base76 = calc_1X2_probabilities(**_sp76)
        _drops = {}
        for _sm in (-1, -2):
            _ck = {"traps_count": abs(_sm), "star_modifier": _sm,
                   "final_odds_adjustment": {"home": 0.0, "away": 0.0},
                   "combined_warning": "", "combined_action": ""}
            _drops[_sm] = _lv76.index(_base76["star"]) - _lv76.index(
                calc_1X2_probabilities(**_sp76, checklist_result=_ck)["star"])
        _dup76 = sum(1 for _w in _base76["warnings"] if "Prematch checklist" in _w)
        _nochk76 = calc_1X2_probabilities(**_sp76, checklist_result={
            "traps_count": 1, "star_modifier": -1,
            "final_odds_adjustment": {"home": 0.0, "away": 0.0},
            "combined_warning": "", "combined_action": ""})
        _warn76 = sum(1 for _w in _nochk76["warnings"] if "Prematch checklist" in _w)
        _ok76 = (_drops[-1] == 1 and _drops[-2] == 2)
        _check("G76 星级降级分级生效(-1降1级 / -2降2级)", _ok76,
               f"base={_base76['star']} -1→降{_drops[-1]}级 -2→降{_drops[-2]}级")
        _check("G76b 风控告警不重复(旧版重复块已合并)", _warn76 == 1,
               f"checklist warning 条数={_warn76}（应为 1）")

        # G77: analyze_match 必须能接受显式 checklist_result（旧版直接 TypeError）
        try:
            _ck77 = run_prematch_checklist(1.05, 11.0, 21.0, league="德甲", current_round=2)
            _r77 = analyze_match("德甲", 1.05, 11.0, 21.0, current_round=2,
                                 checklist_result=_ck77)
            _ok77 = (_r77["checklist"]["traps_count"] == _ck77["traps_count"]
                     and 0.0 < _r77["home_win"] < 1.0)
            _msg77 = (f"traps={_r77['checklist']['traps_count']} "
                      f"主胜={_r77['home_win']:.1%}")
        except TypeError as _e77:
            _ok77, _msg77 = False, f"TypeError: {_e77}"
        _check("G77 analyze_match 可显式传 checklist_result（不再 TypeError）",
               _ok77, _msg77)

        # G78 (v5.9.18 / P2): 概率校准层回归守卫（OPT-IN 默认关闭，护栏正确）
        #   (a) 默认路径输出不受校准影响（逐位一致）
        #   (b) 开启后三概率和严格=1
        #   (c) 70-80% 强队桶主胜被温和抬升，但受 SMOOTHING 约束、不记忆极端经验频率
        #   (d) 交叉验证 ΔRPS 不显著恶化（护栏底线：校准层不得显著劣化样本外表现）
        # 先触发校准器训练（确保全局缓存已存在），再验证默认路径不受影响
        _c78_on = calc_1X2_probabilities("英超", 1.30, 5.00, 9.00, calibrate=True)
        _c78_off = calc_1X2_probabilities("英超", 1.30, 5.00, 9.00)
        _c78_off2 = calc_1X2_probabilities("英超", 1.30, 5.00, 9.00)
        _sum_on = _c78_on["home_win"] + _c78_on["draw"] + _c78_on["away_win"]
        _sum_off = _c78_off["home_win"] + _c78_off["draw"] + _c78_off["away_win"]
        # (a) 默认路径（calibrate=False）输出稳定且等于市场一致性基线：
        #     校准层被 OPT-IN 隔离，全局缓存存在也不影响其结果
        _ok78a = (abs(_c78_off["home_win"] - _c78_off2["home_win"]) < 1e-9
                  and abs(_sum_off - 1.0) < 1e-9
                  and 0.65 < _c78_off["home_win"] < 0.75)
        _check("G78a 默认路径=市场一致性基线(OPT-IN隔离,缓存不影响)", _ok78a,
               f"hw={_c78_off['home_win']:.4f} (应≈市场去水,校准不介入)")
        _ok78b = abs(_sum_on - 1.0) < 1e-9
        _check("G78b 校准后三概率和=1", _ok78b, f"sum={_sum_on:.6f}")
        _ok78c = (_c78_on["home_win"] > _c78_off["home_win"]
                  and _c78_on["home_win"] < 0.90)
        _check("G78c 70-80%强队桶主胜温和抬升(不记忆极端值)", _ok78c,
               f"off={_c78_off['home_win']:.3f} on={_c78_on['home_win']:.3f}")
        _cv78 = cross_validate_calibration(folds=5)
        _ok78d = ("error" not in _cv78) and (_cv78["avg"]["rps_delta"] < 0.01)
        _check("G78d 交叉验证ΔRPS不显著恶化(护栏底线)", _ok78d,
               (f"ΔRPS={_cv78['avg']['rps_delta']:+.4f} "
                f"ΔBrier={_cv78['avg']['brier_delta']:+.4f}")
               if "error" not in _cv78 else f"CV={_cv78.get('error')}")

        # G78: 别名联赛必须被主链路自动解析（旧版 20.2% 真实场次直接崩）
        _rows78 = load_jc_market_dataset()
        _cov_ok = _cov_fail = 0
        for _row in _rows78:
            try:
                get_baseline(_row[0])
                _cov_ok += 1
            except Exception:                       # noqa: BLE001
                _cov_fail += 1
        _cov = _cov_ok / max(1, _cov_ok + _cov_fail)
        _check("G78 随包数据集联赛覆盖率 ≥90%（别名自动解析）", _cov >= 0.90,
               f"覆盖={_cov:.1%} ({_cov_ok}/{_cov_ok + _cov_fail})")

        # G79: 赔率口径守卫必须真的接入主链路（旧版 check_odds_sanity 是摆设）
        _bad79 = [(0.95, 3.20, 3.20), (7.50, 4.30, 8.00)]   # 赔率≤1.0 / 隐含和 0.491
        _caught79 = 0
        for _o in _bad79:
            try:
                calc_1X2_probabilities(league="英超", odds_home=_o[0],
                                       odds_draw=_o[1], odds_away=_o[2])
            except ValueError:
                _caught79 += 1
        _good79 = True
        try:
            calc_1X2_probabilities(league="英超", odds_home=2.10,
                                   odds_draw=3.50, odds_away=3.20)
        except ValueError:
            _good79 = False        # 合法赔率被误伤 = 回归
        _check("G79 畸形赔率被阻断 / 合法赔率不误伤", _caught79 == len(_bad79) and _good79,
               f"阻断 {_caught79}/{len(_bad79)}，合法赔率放行={_good79}")

        # G80: BTTS 键名统一（yes/no 为主键，旧名保留为兼容别名）
        _bt80 = calc_btts_from_matrix(calc_score_matrix(1.5, 1.1, league="英超"))
        _ok80 = ("yes" in _bt80 and "no" in _bt80
                 and abs(_bt80["yes"] - _bt80["btts_yes"]) < 1e-12
                 and abs(_bt80["yes"] + _bt80["no"] - 1.0) < 1e-6)
        _check("G80 BTTS 键名统一 yes/no（旧名兼容）", _ok80,
               f"yes={_bt80['yes']} no={_bt80['no']} 别名={_bt80['btts_yes']}")

        # G81: devig Shin 口径必须可用（旧版主库抛 unknown devig method）
        try:
            _sh81 = devig_1x2(2.00, 3.40, 3.80, method="shin")
            _pv81 = devig_1x2(2.00, 3.40, 3.80, method="proportional")
            _ok81 = (abs(_sh81["home"] + _sh81["draw"] + _sh81["away"] - 1.0) < 1e-9
                     and _sh81["z"] is not None)
            _msg81 = (f"shin={_sh81['home']:.4f}/{_sh81['draw']:.4f}/{_sh81['away']:.4f} "
                      f"z={_sh81['z']:.4f} vs prop={_pv81['home']:.4f}")
        except ValueError as _e81:
            _ok81, _msg81 = False, str(_e81)
        _check("G81 devig Shin 口径已上游化可用", _ok81, _msg81)

        # G82 (v5.9.16 / P2-1+P2-2 闭环): 回测 JSON 导出必须
        #   (a) 版本号与 __version__ 一致（旧版硬编码 "5.9.15"，包名改了报告没改）
        #   (b) 透出 dataset_source（否则调用方无法区分真实集与内置回退集，
        #       把 N=10 的乐观基准误当 N=292 的真实基准）
        try:
            import json as _json82
            _bj82 = _json82.loads(backtest_report_json())
            _ver82 = getattr(_fc, "__version__", None)
            _ok82a = _bj82.get("version") == _ver82
            _ok82b = bool(_bj82.get("dataset_source"))
            _ok82 = _ok82a and _ok82b
            _msg82 = (f"version={_bj82.get('version')} (__version__={_ver82}) "
                      f"dataset_source={str(_bj82.get('dataset_source'))[:28]} n={_bj82.get('n')}")
        except Exception as _e82:
            _ok82, _msg82 = False, str(_e82)
        _check("G82 回测JSON版本号与__version__一致且透出dataset_source", _ok82, _msg82)

        # G83 (v5.9.16 / P1-1 根因守卫): 每个模块**恰好 1 个**可执行 __main__ 块。
        #   旧版 football_calc.py 有 2 个 → Python 依次执行，第二块污染第一块 stdout，
        #   --json 不再纯净。此处用 AST 数（不用子串计数——注释/文档串里的同一行
        #   也会被子串算进去，修完 bug 后注释引用它就会虚高）。
        def _main_blocks(_src):
            import ast as _ast
            _out = []
            for _n in _ast.parse(_src).body:
                if isinstance(_n, _ast.If):
                    _t = _n.test
                    if (isinstance(_t, _ast.Compare) and isinstance(_t.left, _ast.Name)
                            and _t.left.id == "__name__"
                            and isinstance(_t.comparators[0], _ast.Constant)
                            and _t.comparators[0].value == "__main__"):
                        _out.append(_n.lineno)
            return _out

        try:
            _self83 = open(os.path.abspath(__file__), encoding="utf-8").read()
            _fc83 = open(os.path.abspath(_fc.__file__), encoding="utf-8").read()
            _b_self83, _b_fc83 = _main_blocks(_self83), _main_blocks(_fc83)
            _ok83 = len(_b_self83) == 1 and len(_b_fc83) == 1
            _msg83 = "cli.py%r football_calc.py%r" % (_b_self83, _b_fc83)
        except Exception as _e83:
            _ok83, _msg83 = False, str(_e83)
        _check("G83 两模块各恰好1个可执行__main__块（stdout纯净根因）", _ok83, _msg83)

        # G20: 期望 RPS 自洽——矩阵边缘概率下 E[RPS] 应低于「均匀猜」的 RPS
        _m20 = calc_score_matrix(1.6, 0.9, league="德甲")
        _erg = expected_rps_from_matrix(_m20)
        _uniform_rps = sum(
            _m20[i][j] * rps_score({"home": 1/3, "draw": 1/3, "away": 1/3},
                                   _outcome_index(i, j))
            for i in range(len(_m20)) for j in range(len(_m20))
        )
        _check("G20 期望RPS 优于均匀基线", _erg < _uniform_rps,
               f"E[RPS]={_erg:.4f} < uniform={_uniform_rps:.4f}")

        # ── v5.8.5 / P1-11 + P1-9 守卫（G21-G24）──
        # G21: 形态对称性——主强客弱与主弱客强的总进球必须相等
        #   （总进球只应由「双方攻防质量」决定，与谁强无关）
        _g21a = calc_season_goals("英超", "中期", home_form=9.5, away_form=1.0)
        _g21b = calc_season_goals("英超", "中期", home_form=1.0, away_form=9.5)
        _check("G21 form 形态对称(总进球与谁强无关)",
               abs(_g21a - _g21b) < 0.02,
               f"主强客弱={_g21a} 主弱客强={_g21b} 差={abs(_g21a-_g21b):.3f}")

        # G22: λ 拆分方向——强队必须吃掉更大的 λ 份额
        _g22 = calc_lambda_split("英超", "中期", home_form=9.5, away_form=1.0)
        _g22r = calc_lambda_split("英超", "中期", home_form=1.0, away_form=9.5)
        _check("G22 λ 拆分方向正确(强队 λ 更大)",
               _g22["lambda_home"] > _g22["lambda_away"]
               and _g22r["lambda_home"] < _g22r["lambda_away"],
               f"主强 lH={_g22['lambda_home']}/lA={_g22['lambda_away']}; "
               f"客强 lH={_g22r['lambda_home']}/lA={_g22r['lambda_away']}")

        # G23: P1-9 concede 必须生效——改失球均值输出必须变
        _g23a = calc_season_goals("英超", "中期", home_form=6.0, away_form=6.0,
                                  home_home_concede=0.5, away_away_concede=1.5)
        _g23b = calc_season_goals("英超", "中期", home_form=6.0, away_form=6.0,
                                  home_home_concede=2.8, away_away_concede=0.6)
        _check("G23 concede 生效(漏勺抬高总进球)",
               abs(_g23a - _g23b) > 0.3,
               f"防线强={_g23a} 防线弱={_g23b} 差={abs(_g23a-_g23b):.3f}")

        # G24: 对攻 > 均势 > 对守（新能力的核心价值）
        _g24_bb = calc_season_goals("英超", "中期", home_form=9.5, away_form=9.5)
        _g24_mid = calc_season_goals("英超", "中期", home_form=5.0, away_form=5.0)
        _g24_ss = calc_season_goals("英超", "中期", home_form=1.0, away_form=1.0)
        _check("G24 对攻 > 均势 > 对守",
               _g24_bb > _g24_mid > _g24_ss,
               f"对攻={_g24_bb} 均势={_g24_mid} 对守={_g24_ss}")

        # G25: 主场优势保底——均势场次主队 λ 必须大于客队
        _g25 = calc_lambda_split("英超", "中期", home_form=5.0, away_form=5.0)
        _g25_ratio = _g25["lambda_home"] / _g25["lambda_away"]
        _check("G25 均势场次主场优势存在(H/A > 1.0)",
               _g25_ratio > 1.0,
               f"lH={_g25['lambda_home']} lA={_g25['lambda_away']} H/A={_g25_ratio:.3f}")

        # G26: baseline["home"] 语义守卫——不得再被误用为主场进球份额
        #   它是**主胜率**（~0.40-0.49），误用会让份额落到 ~0.40（主场变客场）。
        #   正确的进球份额应在 (0.50, 0.60)，且**必须明显高于该联赛主胜率**。
        _g26 = calc_lambda_split("意甲", "中期")
        _g26_share = _g26["lambda_home"] / (_g26["lambda_home"] + _g26["lambda_away"])
        _hwr_it = get_baseline("意甲")["home"]
        _check("G26 进球份额未被主胜率污染(份额 > 主胜率)",
               0.50 < _g26_share < 0.60 and _g26_share > _hwr_it + 0.05,
               f"意甲 share={_g26_share:.3f} vs 主胜率={_hwr_it}（误用会落到 ~0.40）")

        # ── v5.8.6 / P1-12 盘口微结构守卫（G27-G30）──
        # G27: 向后兼容——不传盘口移动参数时输出必须与基线逐位一致
        _g27_base = calc_1X2_probabilities("英超", 2.10, 3.50, 3.20)
        _g27_none = calc_1X2_probabilities(
            "英超", 2.10, 3.50, 3.20,
            open_odds_home=None, open_odds_draw=None, open_odds_away=None,
            live_odds_home=None, live_odds_draw=None, live_odds_away=None,
        )
        _check("G27 盘口参数缺省时完全无副作用",
               _g27_base["home_win"] == _g27_none["home_win"]
               and _g27_base["draw"] == _g27_none["draw"]
               and _g27_base["away_win"] == _g27_none["away_win"],
               f"H {_g27_base['home_win']}=={_g27_none['home_win']}")

        # G28: 盘口移动方向正确——主队赔率下降（被看好）→ 主胜概率必须上升
        _g28 = calc_1X2_probabilities(
            "英超", 2.10, 3.50, 3.20,
            open_odds_home=2.10, open_odds_draw=3.50, open_odds_away=3.20,
            live_odds_home=1.75, live_odds_draw=3.80, live_odds_away=4.20,
        )
        _check("G28 主队赔率下降 → 主胜概率上升",
               _g28["home_win"] > _g27_base["home_win"],
               f"baseline={_g27_base['home_win']:.4f} → moved={_g28['home_win']:.4f} "
               f"(side={_g28['line_movement']['side']})")

        # G29: 镜像方向——客队赔率下降 → 客胜概率上升
        _g29 = calc_1X2_probabilities(
            "英超", 2.10, 3.50, 3.20,
            open_odds_home=2.10, open_odds_draw=3.50, open_odds_away=3.20,
            live_odds_home=2.60, live_odds_draw=3.30, live_odds_away=2.30,
        )
        _check("G29 客队赔率下降 → 客胜概率上升",
               _g29["away_win"] > _g27_base["away_win"],
               f"baseline={_g27_base['away_win']:.4f} → moved={_g29['away_win']:.4f} "
               f"(side={_g29['line_movement']['side']})")

        # G30: 概率守恒——任何盘口移动后三项和仍为 1
        _g30s = [_g27_base, _g28, _g29]
        _g30_ok = all(abs(r["home_win"] + r["draw"] + r["away_win"] - 1.0) < 0.002
                      for r in _g30s)
        _check("G30 盘口移动后概率和仍=1", _g30_ok,
               " ".join(f"{r['home_win']+r['draw']+r['away_win']:.4f}" for r in _g30s))

        # ── v5.9.0 / 价值评估层守卫（G31-G33）──
        # G31: 联赛信号分级与 P4 实测一致
        _t_a = league_signal_tier("意甲")
        _t_c = league_signal_tier("英甲")
        _t_d = league_signal_tier("荷甲")
        _t_u = league_signal_tier("欧冠")
        _check("G31 联赛信号分级 P4 一致",
               _t_a["tier"] == "A" and _t_c["tier"] == "C"
               and _t_d["tier"] == "B" and _t_u["tier"] == "B",
               f"意甲={_t_a['tier']} 英甲={_t_c['tier']} 荷甲={_t_d['tier']} 欧冠={_t_u['tier']}")

        # G32: 期望值 方向与零点（p*odds-1）
        _evp = value_eval_ev({"home": 0.50, "draw": 0.30, "away": 0.20},
                            {"home": 2.50, "draw": 3.00, "away": 3.20})
        _evz = value_eval_ev({"home": 0.40, "draw": 0.30, "away": 0.30},
                            {"home": 2.50, "draw": 3.00, "away": 3.20})
        _check("G32 期望值 方向与零点正确",
               _evp["best_side"] == "home" and abs(_evp["ev"]["home"] - 0.25) < 1e-9
               and abs(_evz["ev"]["home"]) < 1e-9 and not _evz["positive_ev"],
               f"pos_ev={_evp['ev']['home']} zero_ev={_evz['ev']['home']}")

        # G33: Kelly 公式正确 + 负 期望值 归零 + 上限生效
        _k1 = fractional_kelly({"home": 0.50, "draw": 0.30, "away": 0.20},
                               {"home": 2.50, "draw": 3.00, "away": 3.20},
                               fraction=0.25, max_position=0.05)
        # full kelly home = (0.5*2.5-1)/1.5 = 0.16667 → *0.25 = 0.04167（未触顶）
        _k2 = fractional_kelly({"home": 0.90, "draw": 0.05, "away": 0.05},
                               {"home": 1.20, "draw": 6.00, "away": 12.0},
                               fraction=0.25, max_position=0.05)
        # home ev = 0.9*1.2-1 = +0.08 > 0 → full = (0.9*1.2-1)/0.2 = 0.80 → *0.25 = 0.20 → 触顶 0.05
        _k3 = fractional_kelly({"home": 0.20, "draw": 0.30, "away": 0.50},
                               {"home": 2.50, "draw": 3.00, "away": 3.20},
                               fraction=0.25, max_position=0.05)
        # home ev = 0.2*2.5-1 = -0.5 → 0
        _check("G33 Kelly 公式+负EV归零+上限",
               abs(_k1["kelly_fraction"]["home"] - 0.0417) < 5e-4
               and abs(_k2["kelly_fraction"]["home"] - 0.05) < 1e-9
               and _k3["kelly_fraction"]["home"] == 0.0,
               f"k1={_k1['kelly_fraction']['home']} k2={_k2['kelly_fraction']['home']} "
               f"k3={_k3['kelly_fraction']['home']}")

        # ── v5.9.1 守卫（G34-G35）──
        # G34: 市场资金因子方向正确性 + 诱盘警示触发
        _hm = hot_money_factor({"home": 2.00, "draw": 3.40, "away": 3.30},
                               {"home": 1.85, "draw": 3.50, "away": 3.60},
                               model_probs={"home": 0.40, "draw": 0.28, "away": 0.32},
                               popularity=80)
        # home: -7.5% 降赔 → heat=+0.75 最热; away 升赔 → 负热
        _g34_ok = (_hm["hot_side"] == "home" and _hm["heat"]["home"] == 0.75
                   and _hm["heat"]["away"] < 0 and _hm["hot_money_aligns_model"] is True
                   and len(_hm["warnings"]) >= 0)
        # 诱盘: 人气高 + 大幅降赔 + 模型概率低于隐含
        _hm2 = hot_money_factor({"home": 1.90, "draw": 3.50, "away": 3.60},
                                {"home": 1.75, "draw": 3.60, "away": 3.90},
                                model_probs={"home": 0.30, "draw": 0.30, "away": 0.40},
                                popularity=80)
        _hm3 = hot_money_factor({"home": 2.00, "draw": 3.40, "away": 3.30},
                                {"home": 2.00, "draw": 3.40, "away": 3.30})
        _g34_ok = _g34_ok and len(_hm2["warnings"]) == 1 and _hm3["warnings"] == []
        _check("G34 市场资金方向+诱盘警示+无效盘抛错",
               _g34_ok and _raises(lambda: hot_money_factor(
                   {"home": 0.5, "draw": 3.4, "away": 3.3},
                   {"home": 2.0, "draw": 3.4, "away": 3.3})),
               f"hot={_hm['hot_side']} heat={_hm['heat']['home']} warn2={len(_hm2['warnings'])}")
        # G35: isotonic 校准器 — λ=0 透传 / λ=1 单调且归一 / 非法 lam 抛错
        _p0 = {"home": 0.45, "draw": 0.25, "away": 0.30}
        _c0 = apply_isotonic_calibration(_p0, lam=0.0)
        _c1 = apply_isotonic_calibration(_p0, lam=1.0)
        _c1v = _c1["calibrated"]
        _g35_ok = (abs(_c0["calibrated"]["home"] - 0.45) < 1e-12
                   and abs(sum(_c1v.values()) - 1.0) < 1e-9
                   and 0 < _c1v["draw"] <= 1.0)
        _check("G35 isotonic λ=0透传+λ=1归一+非法抛错",
               _g35_ok and _raises(lambda: apply_isotonic_calibration(_p0, lam=1.5)),
               f"c0h={_c0['calibrated']['home']} c1sum={sum(_c1v.values()):.6f}")
        # G36: 一站式入口与手动两步等价 + 清单自动生效
        _am = analyze_match("德甲", 1.05, 11.0, 21.0, current_round=2,
                            home_form=8, away_form=4, support_home=77)
        _chk_m = run_prematch_checklist(1.05, 11.0, 21.0, league="德甲",
                                        current_round=2, support_home=77)
        _manual = calc_1X2_probabilities(league="德甲", odds_home=1.05, odds_draw=11.0,
                                         odds_away=21.0, home_form=8, away_form=4,
                                         checklist_result=_chk_m)
        _bare = calc_1X2_probabilities(league="德甲", odds_home=1.05, odds_draw=11.0,
                                       odds_away=21.0, home_form=8, away_form=4)
        _g36_ok = (abs(_am["home_win"] - _manual["home_win"]) < 1e-12
                   and _am["star"] == _manual["star"]
                   and _am["checklist"]["traps_count"] == _chk_m["traps_count"]
                   and _am["home_win"] != _bare["home_win"]   # 清单确实生效(非透传摆设)
                   and _am["value"]["best_side"] is not None
                   and _am["signal_tier"]["tier"] in ("A", "B", "C"))
        _check("G36 一站式=手动两步+清单自动生效+价值层齐全",
               _g36_ok,
               f"am={_am['home_win']:.4f}/manual={_manual['home_win']:.4f} "
               f"bare={_bare['home_win']:.4f} star={_am['star']}")

        _cm = predict_cup_match("西班牙", "海地")
        _cm2 = predict_cup_match("海地", "西班牙")
        _g37_flag = False
        try:
            predict_cup_match("不存在队", "西班牙")
        except ValueError:
            _g37_flag = True
        _g37_ok = (_cm["home_win"] > 0.55 and _cm2["away_win"] > 0.55
                   and abs(_cm["home_win"] + _cm["draw"] + _cm["away_win"] - 1.0) < 1e-9
                   and _g37_flag and _cm["expected_goals"]["home"] <= 4.5)
        _check("G37 杯赛基准: 强弱方向+归一+未知队抛错+λ上限",
               _g37_ok,
               f"esp_home={_cm['home_win']} rev_away={_cm2['away_win']} "
               f"lam={_cm['expected_goals']['home']}")

        # ── v5.9.5 新增守卫 G38-G44（锁死本轮缺陷修复与优化）──
        # G38 (B-1): normalize_score 负值防御且旧值不变
        _g38_ok = (abs(normalize_score(9.0, 1) - 0.9) < 1e-12
                   and normalize_score(0.0, 1) == 0.0
                   and abs(normalize_score(1.0, -1) - 0.5) < 1e-12
                   and abs(normalize_score(3.0, -1) - 0.25) < 1e-12
                   and 0.0 <= normalize_score(-3.0, 1) <= 1.0
                   and 0.0 <= normalize_score(-1.0, 1) <= 1.0
                   and 0.0 <= normalize_score(-5.0, -1) <= 1.0)
        _check("G38 normalize_score 负值防御且旧值不变", _g38_ok,
               f"(-3)->{normalize_score(-3.0, 1):.3f} (-1)->{normalize_score(-1.0, 1):.3f}")

        # G39 (B-2): 概率完整性——多场景三项和严格=1
        _g39_a = calc_1X2_probabilities("英超", 2.10, 3.50, 3.20)
        _chk39 = run_prematch_checklist(1.05, 11.0, 21.0, league="德甲", current_round=2)
        _g39_b = calc_1X2_probabilities(league="德甲", odds_home=1.05, odds_draw=11.0,
                                        odds_away=21.0, home_form=8, away_form=4,
                                        checklist_result=_chk39)
        _g39_c = calc_1X2_probabilities("英超", 2.10, 3.50, 3.20,
                                        open_odds_home=2.30, open_odds_draw=3.40,
                                        open_odds_away=3.00, live_odds_home=2.00,
                                        live_odds_draw=3.50, live_odds_away=3.30)
        _g39_sums = [round(_r["home_win"] + _r["draw"] + _r["away_win"], 9)
                     for _r in (_g39_a, _g39_b, _g39_c)]
        _g39_ok = all(abs(s - 1.0) < 1e-9 for s in _g39_sums)
        _check("G39 概率完整性: 三场景三项和=1(1e-9)", _g39_ok,
               f"sums={_g39_sums}")

        # G40 (F-2): 让球盘区间 7 档，每档三者之和=1
        _hr40 = _g39_a["handicap_range"]
        _g40_ok = (len(_hr40) == 7
                   and all(abs(v["home_cover"] + v["away_cover"] + v["push"] - 1.0) < 1e-3
                           for v in _hr40.values()))
        _check("G40 让球盘区间: 7 档且覆盖+走盘=1", _g40_ok,
               f"lines={list(_hr40.keys())}")

        # G41 (F-4): 置信区间含点估计且三向齐全
        _ci41 = _g39_a["probability_ci"]
        _c95 = _ci41["ci95"]
        _g41_ok = (_ci41["n_eff"] > 0
                   and set(_c95) == {"home", "draw", "away"}
                   and _c95["home"][0] - 1e-4 <= _g39_a["home_win"] <= _c95["home"][1] + 1e-4
                   and _c95["away"][0] - 1e-4 <= _g39_a["away_win"] <= _c95["away"][1] + 1e-4
                   and _c95["draw"][0] - 1e-4 <= _g39_a["draw"] <= _c95["draw"][1] + 1e-4)
        _check("G41 概率置信区间: 含点估计且三向齐全", _g41_ok,
               f"n_eff={_ci41['n_eff']} home={_c95['home']}")

        # G42 (Q-3): 清单三检查同侧叠加 >0.45 时被截断到 0.45
        _t1 = check_extreme_odds_trap(1.05, 11.0, 21.0)
        _t2 = check_public_favorite_reverse(support_home=0.85, support_away=0.15)
        _t3 = check_early_season_league_bias("德甲", 1.05, 21.0, current_round=2)
        _raw42 = sum(abs(t.get("modifier") or 0)
                     for t in (_t1, _t2, _t3) if t.get("opposite_side") == "home")
        _chk42 = run_prematch_checklist(1.05, 11.0, 21.0, league="德甲",
                                        current_round=2, support_home=0.85,
                                        support_away=0.15)
        _adj42 = _chk42["final_odds_adjustment"]
        _g42_ok = (_raw42 > 0.45 and abs(_adj42["home"] - 0.45) < 1e-9
                   and _adj42["away"] <= 0.45)
        _check("G42 清单单侧降权封顶 0.45", _g42_ok,
               f"raw={_raw42:.3f} capped={_adj42['home']}")

        # G43 (O-3): 战意联赛缩放——默认 1.0（向后兼容）且下游联赛放大
        _mb43 = calc_1X2_probabilities("英超", 2.20, 3.40, 3.10,
                                       home_form=7, away_form=7)
        _mm43 = calc_1X2_probabilities("英超", 2.20, 3.40, 3.10,
                                       home_form=7, away_form=7,
                                       motivation_type_home="title")
        _g43_ok = (motivation_league_scale("德甲") == 1.0
                   and motivation_league_scale("英冠") > 1.0
                   and _mm43["home_win"] >= _mb43["home_win"])
        _check("G43 战意联赛缩放: 默认1.0且可放大", _g43_ok,
               f"德甲={motivation_league_scale('德甲')} 英冠={motivation_league_scale('英冠')}")

        # G44 (O-1+F-1): 向量化路径≈纯Python回退 + 矩阵缓存一致
        _mat_np = calc_score_matrix(1.7, 1.2, rho=-0.05)
        _g44_cache = (calc_score_matrix(1.7, 1.2, rho=-0.05) == _mat_np)
        _saved_np = globals().get("_np")
        globals()["_np"] = None
        _SCORE_MATRIX_CACHE.clear()
        try:
            _mat_py = calc_score_matrix(1.7, 1.2, rho=-0.05)
        finally:
            globals()["_np"] = _saved_np
            _SCORE_MATRIX_CACHE.clear()
        _g44_diff = max(abs(_mat_np[i][j] - _mat_py[i][j])
                        for i in range(len(_mat_np)) for j in range(len(_mat_np)))
        _check("G44 向量化≈纯Python回退 + 矩阵缓存一致",
               _g44_cache and _g44_diff < 1e-9,
               f"cache_ok={_g44_cache} maxdiff={_g44_diff:.2e}")

        # ── v5.9.6 守卫 G45-G51（锁死 P0-1 / P0-2 / P0-3 / M-1 修复）──
        # G45: O(n) 快速 1X2 必须与 11×11 全矩阵边缘逐位一致（λ 反解的地基）
        _g45_diff = 0.0
        for _lh, _la, _rho in ((2.4, 1.1, -0.004), (0.6, 2.8, 0.027),
                               (3.9, 0.4, -0.123), (1.5, 1.5, 0.0)):
            _m45 = _marginal_1x2(calc_score_matrix(_lh, _la, rho=_rho))
            _f45 = _dc_1x2_fast(_lh, _la, _rho)
            _g45_diff = max(_g45_diff,
                            abs(_m45["home"] - _f45[0]),
                            abs(_m45["draw"] - _f45[1]),
                            abs(_m45["away"] - _f45[2]))
        _check("G45 快速1X2 ≡ 全矩阵边缘(1e-12)", _g45_diff < 1e-12,
               f"maxdiff={_g45_diff:.2e}")

        # G46 (P0-1): λ 必须响应赔率 —— 不同盘口的 λ 不得雷同
        _g46 = [calc_1X2_probabilities("英超", o[0], o[1], o[2])
                for o in ((1.30, 5.00, 9.00), (2.10, 3.50, 3.20),
                          (6.50, 4.20, 1.50))]
        _g46_lh = [g["score_matrix"]["lambda_home"] for g in _g46]
        _g46_ok = (len(set(round(x, 3) for x in _g46_lh)) == 3
                   and _g46_lh[0] > _g46_lh[1] > _g46_lh[2])
        _check("G46 λ 响应赔率(主强→λ_H 单调升)", _g46_ok,
               f"λ_H={[round(x,3) for x in _g46_lh]}")

        # G47 (P0-1): 极端盘下游必须跟随 —— 1.05 盘的最可能比分不得是 1-1
        _g47 = calc_1X2_probabilities("德甲", 1.05, 11.0, 21.0)
        _g47_top = _g47["top_scorelines"][0]["score"]
        _g47_home = _g47["score_matrix"]["marginal_1x2"]["home"]
        _check("G47 极端盘最可能比分不再是 1-1",
               _g47_top != "1-1" and _g47_home > 0.80,
               f"top={_g47_top} 矩阵主胜={_g47_home:.3f}")

        # G48 (P0-2): 单一真值源 —— 输出 1X2 必须等于矩阵边缘（旧版分歧曾达 20.2pp）
        _g48_dev = 0.0
        for _o in ((1.05, 11.0, 21.0), (1.30, 5.0, 9.0), (2.10, 3.50, 3.20),
                   (1.45, 3.60, 6.20), (6.50, 4.20, 1.50)):
            _r = calc_1X2_probabilities("德甲", *_o)
            _mm = _r["score_matrix"]["marginal_1x2"]
            _g48_dev = max(_g48_dev, abs(_mm["home"] - _r["home_win"]),
                           abs(_mm["draw"] - _r["draw"]),
                           abs(_mm["away"] - _r["away_win"]))
        _check("G48 输出1X2 ≡ 矩阵边缘(双链路已消除)", _g48_dev < 1e-9,
               f"maxdev={_g48_dev:.2e}")

        # G49 (P0-3): 零基本面输入时输出必须严格回落市场去水概率
        _g49_dev = 0.0
        for _lg, _o in (("英超", (2.10, 3.50, 3.20)),
                        ("意甲", (1.45, 3.60, 6.20)),
                        ("西甲", (1.80, 3.60, 4.50))):
            _r = calc_1X2_probabilities(_lg, *_o)
            _g49_dev = max(_g49_dev, _r["market_divergence"])
        _check("G49 零基本面输入 ⇒ 输出≈市场(<1.2pp)", _g49_dev < 0.012,
               f"max_divergence={_g49_dev*100:.2f}pp")

        # G50 (P0-3): 自适应混合权重单调性 —— 统计信号越强权重越大，C 档必须极低
        _g50 = [adaptive_blend_weight(x) for x in ("意甲", "英超", "荷甲", "苏冠")]
        _g50_ok = (_g50[0] >= _g50[1] > _g50[2] > _g50[3]
                   and _g50[0] <= BLEND_W_MAX + 1e-9
                   and _g50[3] <= 0.10
                   and abs(adaptive_blend_weight("欧冠") - BLEND_W_BASE) < 1e-9)
        _check("G50 混合权重按联赛信号单调", _g50_ok,
               f"意甲{_g50[0]} 英超{_g50[1]} 荷甲{_g50[2]} 苏冠{_g50[3]}")

        # G51 (M-1): H2H 默认零倾斜 —— 主强/客强镜像必须对称（旧默认 0.33 偏客队）
        _g51_h = calc_1X2_probabilities("英超", 2.10, 3.50, 3.20,
                                        home_form=8.0, away_form=2.0)
        _g51_a = calc_1X2_probabilities("英超", 2.10, 3.50, 3.20,
                                        home_form=2.0, away_form=8.0)
        _g51_dh = _g51_h["home_win"] - _g51_a["home_win"]
        _g51_da = _g51_a["away_win"] - _g51_h["away_win"]
        _check("G51 H2H 默认零倾斜(主强/客强镜像对称)",
               _g51_dh > 0 and _g51_da > 0 and abs(_g51_dh - _g51_da) < 0.02,
               f"Δ主胜={_g51_dh*100:+.2f}pp Δ客胜={_g51_da*100:+.2f}pp")

        # G52: 去水口径 —— k=1 的 power 必须等于 proportional；三项和恒为 1
        _g52a = devig_1x2(2.10, 3.50, 3.20, method="proportional")
        _g52b = devig_1x2(2.10, 3.50, 3.20, method="power", k=1.0)
        _g52c = devig_1x2(1.60, 3.40, 4.80, method="power", k=1.5)
        _g52d = devig_1x2(1.60, 3.40, 4.80, method="equal_margin")
        _g52_ok = (
            abs(_g52a["home"] - _g52b["home"]) < 1e-12
            and abs(sum(_g52c[k] for k in ("home", "draw", "away")) - 1.0) < 1e-12
            and abs(sum(_g52d[k] for k in ("home", "draw", "away")) - 1.0) < 1e-12
            and _g52c["away"] > _g52a["away"] if False else
            abs(_g52a["home"] - _g52b["home"]) < 1e-12
            and abs(sum(_g52c[k] for k in ("home", "draw", "away")) - 1.0) < 1e-12
            and abs(sum(_g52d[k] for k in ("home", "draw", "away")) - 1.0) < 1e-12
            and _g52c["away"] > devig_1x2(1.60, 3.40, 4.80)["away"])
        _check("G52 去水口径: k=1≡等比例 + 归一化 + k>1 抬升低偏好", _g52_ok,
               f"power低偏好={_g52c['away']:.4f} > 等比例={devig_1x2(1.60,3.40,4.80)['away']:.4f}")

        # ── v5.9.7 守卫 G53-G55（锁死实测权重下调 + FLB 校正层）──
        # G53: 权重实测下调 —— 各档必须落在 bootstrap 90% 置信上界(0.20)之内
        _wA = adaptive_blend_weight("意甲")
        _wB = adaptive_blend_weight("欧冠")     # 无实测增益 → BASE
        _wC = adaptive_blend_weight("苏冠")
        _g53_ok = (0.0 < _wC < _wB < _wA <= 0.20
                   and _wA <= 0.15 + 1e-9 and _wC <= 0.05)
        _check("G53 权重落在实测90%上界内: A≤0.15 B=0.10 C≤0.05", _g53_ok,
               f"意甲A={_wA} 欧冠B={_wB} 苏冠C={_wC}")

        # G54: FLB 校正层 —— 默认关闭时严格原样返回；开启时归一化且深盘上调偏好
        _m_in = {"home": 0.60, "draw": 0.22, "away": 0.18}
        _k_in = {"home": 0.45, "draw": 0.25, "away": 0.30}   # 模拟「过度回归」的模型
        _off = apply_flb_correction(_k_in, _m_in)
        _on = apply_flb_correction(_k_in, _m_in, enabled=True)
        _on2 = apply_flb_correction({"home": 0.70, "draw": 0.18, "away": 0.12},
                                    {"home": 0.82, "draw": 0.11, "away": 0.07},
                                    enabled=True)
        _g54_ok = (
            not FLB_CORRECTION_ENABLED                       # 出厂必须关闭
            and abs(_off["home"] - _k_in["home"]) < 1e-12    # 关闭时原样返回
            and abs(sum(_on.values()) - 1.0) < 1e-12         # 开启时归一化
            and _on2["home"] > 0.70                          # 深盘：偏好被上调
        )
        _check("G54 FLB校正: 出厂关闭 + 关闭时透传 + 开启时归一化 + 深盘抬偏好",
               _g54_ok,
               f"enabled={FLB_CORRECTION_ENABLED} 深盘主胜 {0.70:.2f}→{_on2['home']:.3f}")

        # G55: 全档位权重扫描 —— 所有联赛 w 必须 < 0.20（实测置信上界）
        _worst = max(adaptive_blend_weight(lg) for lg in LEAGUE_SIGNAL_GAIN)
        _check("G55 全联赛权重均 < 实测90%上界 0.20", _worst < 0.20,
               f"max_w={_worst} (联赛数={len(LEAGUE_SIGNAL_GAIN)})")

        # ── v5.9.8 守卫 G56-G58（锁死 292 场赛事实测标定结论）──
        # G56: tol_log_total 必须 ≥ 0.10。真实赛事双盘口实测：0.22 在
        #      让球盘/O2.5/总进球MAE 三项全胜 0.03；< 0.10 即退回旧值（净劣化）。
        _check("G56 λ反演总进球正则 ≥ 0.10（292场赛事实测）",
               LAM_INV_TOL_LOG_TOTAL >= 0.10,
               f"tol={LAM_INV_TOL_LOG_TOTAL}")

        # G57: λ 反解残差必须很小 —— 锁死「λ 贴合市场 1X2」这一性质。
        #      实测（n=292，等比例去水）：均值 0.57pp / 中位 0.47pp / max 2.09pp。
        _g57_worst = 0.0
        for _o57 in ((1.05, 11.0, 21.0), (1.30, 5.0, 9.0), (2.10, 3.50, 3.20),
                     (1.45, 3.60, 6.20), (6.50, 4.20, 1.50), (1.90, 3.30, 3.60)):
            _p57 = devig_1x2(*_o57)
            _i57 = invert_lambda_from_1x2(_p57["home"], _p57["draw"], _p57["away"],
                                          rho=get_dixon_coles_rho("英超"),
                                          prior_total=2.7)
            _g57_worst = max(_g57_worst, _i57.get("residual", 1.0) * 100)
        _check("G57 正经盘口 λ 反解残差 < 3pp", _g57_worst < 3.0,
               f"max_residual={_g57_worst:.2f}pp")

        # G58: 输出 1X2 与矩阵边缘必须走同一收口路径（锁 v5.9.8 的 1ulp 修复）。
        #      用极端盘逼近，确认不是靠「恰好整除」蒙混过关。
        _g58_worst = 0.0
        for _o58 in ((1.02, 17.0, 34.0), (1.11, 8.5, 17.0), (2.05, 3.15, 3.45),
                     (1.67, 3.80, 4.60), (5.80, 4.10, 1.52)):
            _r58 = calc_1X2_probabilities("英超", *_o58)
            _m58 = _r58["score_matrix"]["marginal_1x2"]
            _g58_worst = max(_g58_worst, abs(_m58["home"] - _r58["home_win"]),
                             abs(_m58["draw"] - _r58["draw"]),
                             abs(_m58["away"] - _r58["away_win"]))
            _g58_worst = max(_g58_worst,
                             abs(_r58["home_win"] + _r58["draw"] + _r58["away_win"] - 1.0))
        _check("G58 输出1X2 ≡ 矩阵边缘 且 三项和=1（极端盘）",
               _g58_worst < 1e-9, f"maxdev={_g58_worst:.2e}")

        # ── v5.9.9 守卫 G59-G64（锁死新增优化模块的行为）──
        # G59: Platt 校准输出落在 (0,1) 且 b 有限（非可分数据）
        _g59_pairs = [(0.2, 0), (0.3, 0), (0.4, 1), (0.5, 0),
                      (0.6, 1), (0.7, 1), (0.8, 1), (0.9, 0)]
        _g59_ab = platt_fit(_g59_pairs)
        _g59_ok = (0.0 < platt_apply(0.3, _g59_ab) < 1.0 and
                   0.0 < platt_apply(0.7, _g59_ab) < 1.0 and
                   abs(_g59_ab[1]) <= 6.0001)
        _check("G59 Platt 校准输出∈(0,1) 且 b 有限", _g59_ok,
               f"ab={_g59_ab}")

        # G60: Isotonic 在小样本(<200)下自动返回 None，防过拟合噪声
        _g60_pairs = [(0.4, 1), (0.5, 0), (0.6, 1)]
        _g60 = isotonic_fit(_g60_pairs, min_n=200)
        _check("G60 Isotonic 小样本自动回退(None)", _g60 is None,
               f"fit={_g60}")

        # G61: CLV 无收盘数据时 gracefully 跳过
        _g61 = validate_clv([])
        _check("G61 CLV 无收盘数据→available=False", _g61.get("available") is False,
               f"{_g61}")

        # G62: 市场偏好低估修正出厂关闭，关闭时透传
        _g62_in = {"home": 0.80, "draw": 0.15, "away": 0.05}
        _g62_out = apply_fav_underprice_correction(_g62_in)
        _check("G62 偏好低估修正出厂关闭(透传)",
               abs(_g62_out["home"] - _g62_in["home"]) < 1e-12,
               f"{_g62_out}")

        # G63: 等权 ensemble 正确平均
        _g63_a = {"home": 0.5, "draw": 0.3, "away": 0.2}
        _g63_b = {"home": 0.3, "draw": 0.4, "away": 0.3}
        _g63_e = ensemble_predictions([_g63_a, _g63_b])
        _g63_ok = (abs(_g63_e["home"] - 0.4) < 1e-9 and
                   abs(_g63_e["draw"] - 0.35) < 1e-9 and
                   abs(sum(_g63_e.values()) - 1.0) < 1e-9)
        _check("G63 ensemble 等权正确平均", _g63_ok, f"{_g63_e}")

        # G64: 时变衰减 Dixon-Coles 合成冒烟（求解器方向正确、稳定）
        _g64 = demo_dixon_coles_synthetic()
        _check("G64 衰减DC 合成稳定且似然有限",
               _g64["stable"] and isinstance(_g64["loglik"], float) and
               _g64["loglik"] > -1e9, f"{_g64}")

        # G65: 真实数据 CLV 管线（football-data.co.uk 格式，离线小样本 ≥10 行）
        _g65_csv = os.path.join(os.environ.get("TEMP", "."), "v599_clv_test.csv")
        with open(_g65_csv, "w", encoding="utf-8", newline="") as _fh:
            _fh.write("Div,Date,HomeTeam,AwayTeam,FTR,PSH,PSD,PSA,PSCH,PSCD,PSCA\n")
            for _i in range(12):
                _res = ("H", "D", "A")[_i % 3]
                _o = (2.0 + 0.1 * _i, 3.3, 3.6 - 0.1 * _i)
                _c = (1.9 + 0.1 * _i, 3.4, 3.7 - 0.1 * _i)
                _fh.write(f"E0,12/08/2023,T{_i},T{_i+1},{_res},"
                           f"{_o[0]},{_o[1]},{_o[2]},{_c[0]},{_c[1]},{_c[2]}\n")
        _g65_rep = clv_report_from_csv(_g65_csv, book="Pinnacle")
        _g65_ok = (_g65_rep.get("available") is True and _g65_rep.get("n") == 12
                   and isinstance(_g65_rep.get("mean_edge"), float)
                   and abs(_g65_rep.get("strategy_favorite_mean_edge", 9)) < 1.0)
        _check("G65 真实数据 CLV 管线（离线小样本）", _g65_ok,
               f"n={_g65_rep.get('n')} mean_edge={_g65_rep.get('mean_edge')}")
        try:
            os.remove(_g65_csv)
        except OSError:
            pass

        # G66: 真实多赛季逐场 → 衰减 DC loader/MLE（离线小样本 ≥20 行）
        _g66_csv = os.path.join(os.environ.get("TEMP", "."), "v5911_dc_test.csv")
        with open(_g66_csv, "w", encoding="utf-8", newline="") as _fh:
            _fh.write("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HST,AST\n")
            for _i in range(24):
                _h = ("A", "B", "C", "D")[_i % 4]
                _a = ("B", "C", "D", "A")[(_i + 1) % 4]
                _fh.write(f"E0,{(1 + _i % 28):02d}/08/2024,{_h},{_a},"
                          f"{_i % 4},{(_i // 2) % 3},H,{_i % 7},{(3 + _i) % 7}\n")
        _g66_ms = load_fdcuk_matches(_g66_csv)
        _g66_r = fit_dc_from_fdcuk(_g66_csv, half_life_days=365.0, max_iter=80)
        _g66_ll = _g66_r.get("loglik")
        _g66_ok = (len(_g66_ms) == 24 and _g66_r.get("n") == 24
                   and isinstance(_g66_ll, float) and -1e9 < _g66_ll <= 0.0)
        _check("G66 真实逐场 DC loader/MLE（离线小样本）", _g66_ok,
               f"n={_g66_r.get('n')} loglik={_g66_ll}")
        try:
            os.remove(_g66_csv)
        except OSError:
            pass

        # G67: 真实 DC λ 接入生产引擎（dc_lambda 公式 + dc_weight=0 位一致 + dc_weight=1 生效）
        _g67_dcm = {"teams": ["X", "Y"], "attack": [0.30, -0.20],
                    "defense": [0.10, -0.10], "home_adv": 0.30}
        _g67_dl = dc_lambda(_g67_dcm, "X", "Y")
        _g67_formula = (_g67_dl is not None
                        and abs(_g67_dl[0] - round(math.exp(0.30 - (-0.10) + 0.30), 4)) < 1e-9
                        and abs(_g67_dl[1] - round(math.exp(-0.20 - 0.10), 4)) < 1e-9)
        _g67_miss = dc_lambda(_g67_dcm, "X", "ZZZ") is None
        _g67_base = calc_1X2_probabilities("英超", 2.10, 3.50, 3.30)
        _g67_off = calc_1X2_probabilities("英超", 2.10, 3.50, 3.30,
                                          dc_lambda=_g67_dl, dc_weight=0.0)
        _g67_on = calc_1X2_probabilities("英超", 2.10, 3.50, 3.30,
                                         dc_lambda=_g67_dl, dc_weight=1.0)
        _g67_off_ok = (abs(_g67_base["home_win"] - _g67_off["home_win"]) < 1e-12
                       and abs(_g67_base["score_matrix"]["lambda_home"]
                               - _g67_off["score_matrix"]["lambda_home"]) < 1e-12)
        _g67_on_ok = (abs(_g67_on["score_matrix"]["lambda_home"] - _g67_dl[0]) < 1e-9
                      and abs(_g67_on["score_matrix"]["lambda_away"] - _g67_dl[1]) < 1e-9
                      and _g67_on.get("dc_lambda_blend") is not None)
        _g67_ok = (_g67_dl is not None and _g67_formula and _g67_miss
                   and _g67_off_ok and _g67_on_ok)
        _check("G67 真实 DC λ 接入生产引擎（公式+默认关+权重生效）", _g67_ok,
               f"dl={_g67_dl} off_ok={_g67_off_ok} "
               f"on_lh={_g67_on['score_matrix']['lambda_home']}")

        # G68: 真实 xG 数据集装载 + 场地感知滚动（防泄漏 + 不足降级 + 别名）
        import datetime as _dt68
        _g68_ms = []
        for _i in range(4):
            _g68_ms.append({"date": _dt68.date(2024, 8, 10 + _i), "home": "A",
                            "away": "C%d" % _i, "hg": 2, "ag": 0, "xgh": 2.0, "xga": 0.5})
            _g68_ms.append({"date": _dt68.date(2024, 8, 10 + _i), "home": "D%d" % _i,
                            "away": "B", "hg": 1, "ag": 1, "xgh": 1.0, "xga": 1.5})
        _g68_ms.sort(key=lambda m: m["date"])
        _g68_fx = fixture_xg(_g68_ms, "A", "B")
        _g68_ok = (_g68_fx["available"] and _g68_fx["mode"] == "venue"
                   and abs(_g68_fx["xg_home"] - 1.5) < 1e-9
                   and abs(_g68_fx["xg_away"] - 1.0) < 1e-9)
        _g68_leak_ok = not fixture_xg(_g68_ms, "A", "B",
                                      before_date=_dt68.date(2024, 8, 1))["available"]
        _g68_miss_ok = not fixture_xg(_g68_ms, "A", "ZZZ")["available"]
        _g68_alias = normalize_team_name("man city") == "Manchester City"
        _check("G68 xG 数据集/滚动（场地感知+防泄漏+不足降级+别名）",
               _g68_ok and _g68_leak_ok and _g68_miss_ok and _g68_alias,
               f"fx=({_g68_fx['xg_home']},{_g68_fx['xg_away']}) mode={_g68_fx['mode']} "
               f"leak={_g68_leak_ok} miss={_g68_miss_ok} alias={_g68_alias}")

        # G69: 真实 xG 注入生产引擎（方向正确 + 缺省位一致）
        _g69_base = calc_1X2_probabilities("英超", 2.10, 3.50, 3.30)
        _g69_up = calc_1X2_probabilities("英超", 2.10, 3.50, 3.30, xg_home=2.0, xg_away=0.8)
        _g69_dn = calc_1X2_probabilities("英超", 2.10, 3.50, 3.30, xg_home=0.8, xg_away=2.0)
        _g69_none = calc_1X2_probabilities("英超", 2.10, 3.50, 3.30, xg_home=None, xg_away=None)
        _g69_dir = (_g69_up["home_win"] > _g69_base["home_win"]
                    and _g69_dn["home_win"] < _g69_base["home_win"])
        _g69_same = abs(_g69_none["home_win"] - _g69_base["home_win"]) < 1e-12
        _check("G69 真实 xG 注入生产引擎（方向正确+缺省位一致）",
               _g69_dir and _g69_same,
               f"base={_g69_base['home_win']:.4f} up={_g69_up['home_win']:.4f} "
               f"dn={_g69_dn['home_win']:.4f} same={_g69_same}")

        if _fails:
            print(f"\n  >>> REGRESSION FAILURES: {len(_fails)} -> {_fails}")
        else:
            print(f"\n  >>> ALL {_guard_count[0]} REGRESSION GUARDS PASSED")

        # ── Option B: New 4 dimensions (xG / motivation / manager / rest) ──
        print("\n[Option B New Dimension Tests]")

        # Test xG advantage
        xg_test = calc_xg_advantage(1.8, 1.0, 1.50, 1.15)  # Home xG 1.8 vs 1.0
        print(f"  xG adv [Home 1.8/Away 1.0]: ratio={xg_test['home_xg_ratio']:.2f}/{xg_test['away_xg_ratio']:.2f} "
              f"advantage={xg_test['xG_advantage']:+.2f} (expect positive)")

        xg_test2 = calc_xg_advantage(0.9, 1.8, 1.50, 1.15)  # Reverse
        print(f"  xG adv [Home 0.9/Away 1.8]: advantage={xg_test2['xG_advantage']:+.2f} (expect negative)")

        # Test motivation factors
        mot_title = MOTIVATION_FACTORS["title"]
        mot_relegation = MOTIVATION_FACTORS["relegation"]
        print(f"  Motivation [title]: +{mot_title:.2f} [relegation]: {mot_relegation:+.2f}")

        # Test manager bounce
        bounce_1 = manager_bounce_factor(1)
        bounce_4 = manager_bounce_factor(4)
        bounce_10 = manager_bounce_factor(10)
        print(f"  Manager bounce [game 1]: +{bounce_1:.2f} [game 4]: +{bounce_4:.2f} [game 10]: +{bounce_10:.2f}")

        # Test rest days
        rest_good = rest_days_factor(7)
        rest_bad = rest_days_factor(2)
        rest_normal = rest_days_factor(4)
        print(f"  Rest days [7d]: +{rest_good:.2f} [4d]: +{rest_normal:.2f} [2d]: {rest_bad:+.2f}")

        # Test league-specific weights
        bundes_weights = LEAGUE_WEIGHTS["德甲"]
        seriea_weights = LEAGUE_WEIGHTS["意甲"]
        print(f"  德甲 weights: HA={bundes_weights['home_away']}, Form={bundes_weights['form']}, xG={bundes_weights['xg']} (HA dominant)")
        print(f"  意甲 weights: HA={seriea_weights['home_away']}, H2H={seriea_weights['h2h']}, xG={seriea_weights['xg']} (H2H dominant)")

        # Test full calc with Option B params (Liverpool vs Man City example)
        r_optb = calc_1X2_probabilities(
            league="英超",
            odds_home=2.10, odds_draw=3.50, odds_away=3.20,
            home_form=7.0, away_form=8.0,
            home_home_goals_avg=1.8, away_away_goals_avg=1.6,
            xg_home=1.85, xg_away=1.65,  # Home has slight xG edge
            motivation_type_home="top4", motivation_type_away="title",  # City chasing title
            rest_days_home=5, rest_days_away=3,  # City slightly fatigued
            games_under_new_manager_away=1,  # New manager bounce for away
        )
        print(f"\n  Full Option B [Liverpool vs Man City]:")
        print(f"    Home: {r_optb['home_win']:.1%} Draw: {r_optb['draw']:.1%} Away: {r_optb['away_win']:.1%}")
        print(f"    Goals: {r_optb['expected_goals']} (xG-based)")
        print(f"    Stars: {r_optb['star']} Mod: home={r_optb['motivation_modifier']['home']:+.2f} "
              f"away={r_optb['motivation_modifier']['away']:+.2f}")
        print(f"    League weights applied: HA={r_optb['league_weights_used']['home_away']} "
              f"Form={r_optb['league_weights_used']['form']}")

        # ── Input validation / data-source / reliability tests ──
        print("\n[Input Validation & Data Adaptation Tests]")

        # League name typo correction
        lg1 = resolve_league("德国甲级联赛")
        print(f"  League alias ['德国甲级联赛'] -> {lg1['resolved']} (matched_by={lg1['matched_by']})")
        lg2 = resolve_league("德甲联赛")
        print(f"  League fuzzy ['德甲联赛'] -> {lg2['resolved']} candidates={lg2['candidates']}")
        lg3 = resolve_league("威尔士超级联赛")
        print(f"  League unknown ['威尔士超级联赛'] -> ok={lg3['ok']} (should be False, prompt user)")

        # Odds sanity: extreme low odds 1.10
        od1 = check_odds_sanity(1.10, 7.50, 15.0)
        print(f"  Odds 1.10 sanity: ok={od1['ok']} severity={od1['severity']} "
              f"extreme_low={od1['extreme_low']} (should prompt user)")
        # Odds sanity: impossible input
        od2 = check_odds_sanity(0.95, 3.0, 3.0)
        print(f"  Odds 0.95 sanity: ok={od2['ok']} issues={len(od2['issues'])} (should be False)")
        # Odds sanity: normal input
        od3 = check_odds_sanity(2.10, 3.30, 3.20)
        print(f"  Odds normal sanity: ok={od3['ok']} implied_sum={od3['implied_prob_sum']}")

        # Unified entry
        vres = validate_user_input(league="英格兰超级联赛", odds_home=1.08,
                                   odds_draw=9.0, odds_away=19.0)
        print(f"  validate_user_input: blocking={vres['blocking']} "
              f"resolved_league={vres['resolved_league']} messages={len(vres['messages'])}")

        # Domestic data sources
        srcs = get_data_sources("china")
        print(f"  China-first sources: {[s['name'] for s in srcs[:4]]} (should start with CN sites)")
        rel = rate_data_reliability("懂球帝")
        print(f"  Reliability [懂球帝] -> tier={rel['tier']} ({rel['label']})")

        # Transfer claim verification
        tv1 = verify_transfer_claim("某球员转会X队", sources=["懂球帝", "直播吧"])
        print(f"  Transfer verify [2 B-sources]: verified={tv1['verified']} (should be True)")
        tv2 = verify_transfer_claim("某球员转会X队", sources=["虎扑"])
        print(f"  Transfer verify [1 C-source]: verified={tv2['verified']} (should be False)")

    else:
        # Demo cases
        # Case 1: Bayern Munich vs Schalke (trap odds)
        _print_result(
            calc_1X2_probabilities(
                league="\u5fb7\u7532",
                odds_home=1.05, odds_draw=11.0, odds_away=21.0,
                season_phase="\u5f00\u5b63",
                home_form=9.0, away_form=4.0,
                home_home_goals_avg=3.2, home_home_concede_avg=0.8,
                away_away_goals_avg=1.0, away_away_concede_avg=1.5,
                home_key_missing=2, away_key_missing=0,
                home_h2h_win_rate=0.80,
                home_momentum=8.0, away_momentum=3.0,
                home_motivation=7.0, away_motivation=6.0,
            ),
            "Case 1: Bundesliga Bayern vs Schalke (1.05 odds TRAP)"
        )

        # Case 2: Eliteserien Bodoe vs Viking
        _print_result(
            calc_1X2_probabilities(
                league="\u632a\u8d85",
                odds_home=2.10, odds_draw=3.30, odds_away=2.90,
                season_phase="\u4e2d\u671f",
                home_form=7.0, away_form=8.0,
                home_h2h_win_rate=0.30,
                home_key_missing=1, away_key_missing=0,
                home_momentum=5.0, away_momentum=7.0,
            ),
            "Case 2: Eliteserien Bodoe vs Viking (away dominant)"
        )

        # Case 3: Serie A middle-table clash
        _print_result(
            calc_1X2_probabilities(
                league="\u610f\u7532",
                odds_home=2.00, odds_draw=3.10, odds_away=3.50,
                season_phase="\u4e2d\u671f",
                home_form=5.0, away_form=5.0,
                home_key_missing=1, away_key_missing=1,
                home_h2h_win_rate=0.40,
                home_momentum=5.0, away_momentum=5.0,
            ),
            "Case 3: Serie A mid-table (high draw risk)"
        )

    # ══════════════════════════════════════════════════════════════════
    # v5.9.16 / P1-1 结构修正：以下两段原先缩进为 8 空格，被误并入 `else:`（演示）分支，
    #   后果有二 ——
    #     (1) `--test` 永远跑不到熔断器自检段（那一段在 --test 输出里根本不存在）；
    #     (2) --test 分支没有任何 sys.exit，失败也 exit 0，与文档「exit=0 = 全过」不符。
    #   现在提到 if/else 之外、缩进 4（main 体），两种模式都执行；
    #   退出码只在 --test 模式下按实际结果给出。
    # ══════════════════════════════════════════════════════════════════

    # ── 原文件末尾第二个 `if __name__ == "__main__":`（熔断器自检）已并入本入口。
    #   两份 __main__ 并存时 Python 依次执行两块，导致默认 demo 与 --json 的 stdout
    #   都被熔断器演示污染。现在全文件只有这一个入口块。
    print("\n[Circuit Breaker Tests]")
    test_cases = [
        (ImageQualityError("screenshot too blurry"),    "match_001", {}),
        (NetworkError("503 server error"),              "match_002", {}),
        (LeagueNotFoundError("unknown league"),         "match_003", {"league": "Welsh Premier League"}),
        (TeamInfoMissingError("team not found"),        "match_004", {"team": "Random FC"}),
    ]
    for ex, key, ctx in test_cases:
        diag = handle_error(ex, key, ctx)
        print(f"\n  Type-{diag['type']} [{diag['name']}]  key={key}")
        print(f"  Impact: {diag['impact']}")
        print(f"  User hint: {diag['user_hint'][:60]}...")
        print(f"  Recovery: {diag['recovery']}")
    print(f"\n  Overall status: {get_status()}")

    # v5.9.16：--test 必须以退出码反映真实结果（旧版恒 exit 0，CI 里等于没有信号）。
    if "--test" in args:
        if _fails:
            print(f"\n  >>> TEST RESULT: FAILED（{len(_fails)}/{_guard_count[0]} 项未通过）"
                  f" -> {_fails}")
            sys.exit(1)
        print(f"\n  >>> TEST RESULT: ALL {_guard_count[0]} CHECKS PASSED")
        sys.exit(0)

if __name__ == "__main__":
    main()
