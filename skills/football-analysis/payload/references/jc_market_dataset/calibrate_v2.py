# -*- coding: utf-8 -*-
"""赛事参考数据集 v2（316 场）标定分析  v2 修正版
A 市场质量   B FLB/去水口径   C 双盘口一致性(最优线推断)   D IPF强度链路混合权重 w*
"""
import io, os, sys, json, math, random, collections

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
AN = os.path.dirname(HERE)
XL = r"C:/Users/EDY/Desktop/新建文件夹 (2)"
sys.path.insert(0, AN)
sys.path.insert(0, os.path.join(AN, "v597", "football-analysis"))
from xlsxread import read_xlsx
import football_calc as F

rows = json.load(io.open(os.path.join(HERE, "reference_dataset_v2.json"), encoding="utf-8"))
full = [r for r in rows if r.get("ok")]
print("可用市场样本: %d 场 × 2 盘口" % len(full))

# ---------- 去水 ----------
def devig_prop(o):
    v = [1 / x for x in o]; s = sum(v)
    return [x / s for x in v]

def devig_power(o, k=1.5):
    v = [(1 / x) ** (1 / k) for x in o]; s = sum(v)
    return [x / s for x in v]

def devig_margin(o):
    v = [1 / x for x in o]; s = sum(v); m = (s - 1) / 3
    return [max(1e-6, x - m) / (s - 3 * m) for x in v]

def devig_shin(o):
    """Shin 1993, `implied` R 包口径: p_i=(sqrt(z^2+4(1-z)pi_i^2/S)-z)/(2(1-z)), z 解 sum p=1"""
    pi = [1 / x for x in o]; S = sum(pi)
    def p_of(z):
        return [(math.sqrt(z * z + 4 * (1 - z) * x * x / S) - z) / (2 * (1 - z)) for x in pi]
    lo, hi = 1e-6, 0.999
    for _ in range(80):
        mid = (lo + hi) / 2
        if sum(p_of(mid)) > 1: lo = mid
        else: hi = mid
    return p_of((lo + hi) / 2)

DEVIGS = {"等比例": devig_prop, "power1.5": devig_power, "等边际": devig_margin, "Shin": devig_shin}

def rps(p, act):
    cp = 0.0; s = 0.0
    for i in range(3):
        cp += p[i]
        s += (cp - (1.0 if act <= i else 0.0)) ** 2
    return s / 2

def ll(p, act):
    return -math.log(max(1e-9, p[act]))

# 自检
assert abs(sum(devig_shin([2.0, 3.4, 3.8])) - 1) < 1e-6
assert abs(sum(devig_prop([2.0, 3.4, 3.8])) - 1) < 1e-6
assert rps([1.0, 0, 0], 0) == 0 and rps([0, 0, 1.0], 0) == 1.0

# ============ A. 市场质量 ============
print("\n" + "=" * 88)
print("A. 市场质量：赛事官方赔率 vs 实际赛果（等比例去水，第一盘口）")
print("=" * 88)
mkt_recs = []
for r in full:
    o = [float(x) for x in r["odds"][:3]]
    mkt_recs.append((r, devig_prop(o), o))
n = len(mkt_recs)
R = sum(rps(p, r["out12"]) for r, p, o in mkt_recs) / n
L = sum(ll(p, r["out12"]) for r, p, o in mkt_recs) / n
HIT = sum(1 for r, p, o in mkt_recs if max(range(3), key=lambda i: p[i]) == r["out12"]) / n
print("整体 n=%d  RPS=%.4f  LogLoss=%.4f  最高概率命中=%.1f%%  平均赔率水平=%.3f"
      % (n, R, L, HIT * 100, sum(r["overround"] for r in full) / len(full)))

by = collections.defaultdict(list)
for r, p, o in mkt_recs:
    by[r["league"]].append((r, p))
print("%-10s %-5s %-8s %-7s" % ("联赛", "n", "RPS", "命中"))
for lg, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
    if len(v) < 5: continue
    rr = sum(rps(p, r["out12"]) for r, p in v) / len(v)
    hh = sum(1 for r, p in v if max(range(3), key=lambda i: p[i]) == r["out12"]) / len(v)
    print("%-10s %-5d %-8.4f %-7.1f%%" % (lg, len(v), rr, hh * 100))

# ============ B. FLB / 去水口径 ============
print("\n" + "=" * 88)
print("B. 偏好-低偏好偏差 + 去水口径对比（第一盘口）")
print("=" * 88)
buckets = collections.defaultdict(lambda: [0, 0.0, 0.0])
for r, p, o in mkt_recs:
    fav = max(range(3), key=lambda i: p[i])
    b = min(int(p[fav] * 10), 9)
    buckets[b][0] += 1
    buckets[b][1] += p[fav]
    buckets[b][2] += 1 if r["out12"] == fav else 0
print("%-14s %-5s %-9s %-9s %-9s" % ("偏好概率档", "n", "预测均值", "实际", "FLB"))
for b in sorted(buckets):
    c, sp, sh = buckets[b]
    print("%-14s %-5d %-9.3f %-9.3f %+9.1fpp" %
          ("%d0-%d0%%" % (b, b + 1) if b < 9 else "90%+", c, sp / c, sh / c, (sh / c - sp / c) * 100))

print("\n去水口径对比（LogLoss / RPS 越低越好）:")
for nm, fn in DEVIGS.items():
    L2 = sum(ll(fn([float(x) for x in r["odds"][:3]]), r["out12"]) for r, p, o in mkt_recs) / n
    R2 = sum(rps(fn([float(x) for x in r["odds"][:3]]), r["out12"]) for r, p, o in mkt_recs) / n
    print("  %-10s LogLoss=%.4f  RPS=%.4f" % (nm, L2, R2))

print("\n低偏好方(客胜)概率：等比例 vs 其他口径（按赔率水平分层）")
for tag, lo, hi in [("水<1.08", 1.0, 1.08), ("水1.08-1.13", 1.08, 1.13), ("水>1.13", 1.13, 2.0)]:
    sub = [(r, [float(x) for x in r["odds"][:3]]) for r, p, o in mkt_recs if lo <= r["overround"] < hi]
    if not sub: continue
    line = "  %-12s n=%-4d" % (tag, len(sub))
    for nm in ("power1.5", "等边际", "Shin"):
        dv = sum(DEVIGS[nm](o)[2] - devig_prop(o)[2] for r, o in sub) / len(sub) * 100
        line += "  %s %+.2fpp" % (nm, dv)
    print(line)

print("\n[B2] 整体校准：市场去水概率 vs 实际频率（含二项显著性）")
tot = {"主胜": [0.0, 0, n], "平局": [0.0, 0, n], "客胜": [0.0, 0, n]}
idxmap = {"主胜": 0, "平局": 1, "客胜": 2}
for r, p, o in mkt_recs:
    for k, i in idxmap.items():
        tot[k][0] += p[i]
        tot[k][1] += 1 if r["out12"] == i else 0
for k, (sp, sh, nn) in tot.items():
    pp, aa = sp / nn, sh / nn
    se = math.sqrt(pp * (1 - pp) / nn)
    z = (aa - pp) / se if se else 0
    print("  %-6s 预测均值=%.4f  实际频率=%.4f  偏差=%+.2fpp  z=%+.2f%s"
          % (k, pp, aa, (aa - pp) * 100, z, "  ←显著" if abs(z) > 1.96 else ""))
# 偏好方整体（排除 70%+ 小样本档）
fav = [(p[max(range(3), key=lambda i: p[i])], 1 if r["out12"] == max(range(3), key=lambda i: p[i]) else 0)
       for r, p, o in mkt_recs if p[max(range(3), key=lambda i: p[i])] < 0.70]
fp = sum(x[0] for x in fav) / len(fav); fa = sum(x[1] for x in fav) / len(fav)
sez = math.sqrt(fp * (1 - fp) / len(fav))
print("  偏好方(<70%%, n=%d) 预测=%.4f 实际=%.4f 偏差=%+.2fpp z=%+.2f"
      % (len(fav), fp, fa, (fa - fp) * 100, (fa - fp) / sez))

# ============ C. λ 反演验证 + 双盘口内部一致性 ============
print("\n" + "=" * 88)
print("C. λ 反演（v5.9.6 主梁）在真实赛事数据上的检验")
print("   只用胜平负盘(v=0)反解 (λh,λa) → 预测让球盘 v 的三项概率 → 对真实赛果打分")
print("=" * 88)

LG2 = {"欧冠": "欧冠", "欧罗巴": "欧联", "韩K": "韩K联", "日职": "日职", "日乙": "日乙",
       "英冠": "英冠", "德乙": "德乙", "法乙": "法乙", "荷乙": "荷乙", "瑞超": "瑞超",
       "挪超": "挪超", "巴甲": "巴甲", "美职足": "美职", "解放者杯": "解放者杯",
       "沙特职业联赛": "沙特职联", "芬兰超级联赛": "芬兰超"}
def lg_of(r):
    return LG2.get(r["league"], r["league"])

def prior_total(r):
    try:
        b = F.get_baseline(lg_of(r))
        if b and b.get("avg_goals"): return float(b["avg_goals"])
    except Exception:
        pass
    return 2.7

def inv_and_pred(r, tol):
    """从胜平负盘反解 λ，再预测让球盘三项概率（不使用让球盘赔率）"""
    o = [float(x) for x in r["odds"][:3]]
    p = devig_prop(o)
    lg = lg_of(r)
    rho = F.get_dixon_coles_rho(lg)
    try:
        inv = F.invert_lambda_from_1x2(p[0], p[1], p[2], rho=rho,
                                       prior_total=prior_total(r),
                                       tol_log_total=tol)
    except Exception:
        return None
    if not inv: return None
    lam_h, lam_a = inv.get("lambda_home"), inv.get("lambda_away")
    if not lam_h or not lam_a: return None
    try:
        mx = F.calc_score_matrix(lam_h, lam_a, rho=rho, max_goals=10)
    except Exception:
        return None
    v = float(r["line"])
    hd = F.calc_handicap_from_matrix(mx, v)
    return ([hd["home_cover"], hd["push"], hd["away_cover"]], inv)

pair_recs = [r for r in full if r["odds"][3] != "NA"]
print("双盘口配对: %d 场（胜平负盘 v=0 + 让球盘 v∈{-3..+3}）" % len(pair_recs))

# ---- C1. 反演残差：DC 流形能否复现已知 1X2 ----
print("\n[C1] 反解残差（Σ|p_fit − p_mkt|，pp）：模型内 LAM_INV_TOL_LOG_TOTAL=%.3f" % F.LAM_INV_TOL_LOG_TOTAL)
res_all, res_by = [], collections.defaultdict(list)
skipped = 0
for r in pair_recs:
    out = inv_and_pred(r, F.LAM_INV_TOL_LOG_TOTAL)
    if not out: skipped += 1; continue
    _, inv = out
    res_all.append(inv.get("residual", float("nan")) * 100)
    res_by[r["league"]].append(inv.get("residual", float("nan")) * 100)
res_all = [x for x in res_all if x == x]
sra = sorted(res_all)
print("  n=%d (跳过 %d)  均值=%.2fpp  中位=%.2fpp  P90=%.2fpp  最大=%.2fpp"
      % (len(res_all), skipped, sum(res_all) / len(res_all), sra[len(sra) // 2],
         sra[int(len(sra) * 0.9)], sra[-1]))
for lg, v in sorted(res_by.items(), key=lambda kv: -sum(kv[1]) / max(1, len(kv[1])))[:6]:
    if len(v) < 5: continue
    print("    %-10s n=%-4d 均值=%.2fpp" % (lg, len(v), sum(v) / len(v)))

# ---- C2. λ 反演预测让球盘 vs 市场让球盘（分歧度） ----
print("\n[C2] 反演预测的让球盘三项概率 vs 市场让球盘去水概率（盲测：不用让球盘赔率）")
devs, lld, rpsd = [], [], []
for r in pair_recs:
    out = inv_and_pred(r, F.LAM_INV_TOL_LOG_TOTAL)
    if not out: continue
    pm, _ = out
    pmkt = devig_prop([float(x) for x in r["odds"][3:]])
    devs.append(max(abs(pm[i] - pmkt[i]) for i in range(3)))
sdv = sorted(devs)
print("  最大分量偏差: 均值=%.2fpp  中位=%.2fpp  P90=%.2fpp"
      % (sum(devs) / len(devs) * 100, sdv[len(sdv) // 2] * 100, sdv[int(len(sdv) * 0.9)] * 100))
# 有符号偏差（模型 − 市场），看系统性方向
sh = sum(inv_and_pred(r, F.LAM_INV_TOL_LOG_TOTAL)[0][0] - devig_prop([float(x) for x in r["odds"][3:]])[0]
         for r in pair_recs if inv_and_pred(r, F.LAM_INV_TOL_LOG_TOTAL)) / len(pair_recs)
print("  让球主胜项系统性偏差: %+.2fpp（正=模型比市场更看好主队）" % (sh * 100))

# ---- C3. 直接对真实赛果打分：反演链 vs 市场让球盘 ----
print("\n[C3] 让球盘赛果打分（out_ah，0=让球主胜 1=走水 2=让球客胜）")
scored = []
for r in pair_recs:
    if "out_ah" not in r: continue
    out = inv_and_pred(r, F.LAM_INV_TOL_LOG_TOTAL)
    if not out: continue
    pm, _ = out
    pmkt = devig_prop([float(x) for x in r["odds"][3:]])
    scored.append((pm, pmkt, r["out_ah"]))
n3 = len(scored)
if n3:
    def sc(idx):
        pa = [(s[idx], s[2]) for s in scored]
        return (sum(rps(p, a_) for p, a_ in pa) / n3, sum(ll(p, a_) for p, a_ in pa) / n3,
                sum(1 for p, a_ in pa if max(range(3), key=lambda i: p[i]) == a_) / n3 * 100)
    a = sc(0)
    b = sc(1)
    print("  %-22s %-8s %-8s %-8s" % ("", "RPS", "LogLoss", "命中"))
    print("  %-22s %-8.4f %-8.4f %-8.1f%%" % ("λ反演链(仅用胜平负盘)", a[0], a[1], a[2]))
    print("  %-22s %-8.4f %-8.4f %-8.1f%%" % ("市场让球盘赔率", b[0], b[1], b[2]))
    print("  → 反演链相对市场 LogLoss 差 %+.4f（负=反演更优）" % (a[1] - b[1]))

# ---- C4. tol_log_total 灵敏度：用让球盘真实赛果反选最优正则强度 ----
print("\n[C4] 总进球正则 tol_log_total 灵敏度（用让球盘真实赛果打分选优，n=%d）" % n3)
print("  %-8s %-9s %-9s %-8s %-9s" % ("tol", "RPS", "LogLoss", "命中", "反解残差pp"))
TOLS = (0.0, 0.01, 0.03, 0.05, 0.10, 0.22, 0.50)
base = [r for r in pair_recs if "out_ah" in r]
PRE = {}          # tol -> [(probs, actual), ...]
RES = {}          # tol -> 平均反解残差 pp
for tol in TOLS:
    seq, rr = [], []
    for r in base:
        out = inv_and_pred(r, tol)
        if not out: continue
        pm, inv = out
        seq.append((pm, r["out_ah"]))
        rr.append(inv.get("residual", float("nan")) * 100)
    PRE[tol] = seq
    rr = [x for x in rr if x == x]
    RES[tol] = sum(rr) / max(1, len(rr))
best = None
for tol in TOLS:
    seq = PRE[tol]; m = len(seq)
    m_r = sum(rps(p, a) for p, a in seq) / m
    m_l = sum(ll(p, a) for p, a in seq) / m
    hh = sum(1 for p, a in seq if max(range(3), key=lambda i: p[i]) == a) / m * 100
    tag = " ← 现版本默认" if abs(tol - F.LAM_INV_TOL_LOG_TOTAL) < 1e-9 else ""
    print("  %-8s %-9.4f %-9.4f %-8.1f%% %-9.2f%s"
          % ("off" if tol == 0 else tol, m_r, m_l, hh, RES[tol], tag))
    if best is None or m_l < best[1]: best = (tol, m_l)
print("  → LogLoss 最优 tol_log_total = %s（现版本 %.3f）"
      % ("off" if best[0] == 0 else best[0], F.LAM_INV_TOL_LOG_TOTAL))
# bootstrap：tol 排序是否稳定
rng2 = random.Random(11)
mm = len(PRE[TOLS[0]])
wins = collections.Counter(); gain = []
for _ in range(200):
    idx = [rng2.randrange(mm) for _ in range(mm)]
    sc = {}
    for tol in TOLS:
        seq = PRE[tol]
        sc[tol] = sum(ll(seq[i][0], seq[i][1]) for i in idx) / mm
    b = min(sc.items(), key=lambda x: x[1])
    wins[b[0]] += 1
    gain.append(sc[0.0] - sc[F.LAM_INV_TOL_LOG_TOTAL])
print("  bootstrap 200 次最优 tol 分布:", dict(sorted(wins.items())))
gain.sort()
print("  ΔLogLoss(off − 当前默认%.2f): 均值 %+.4f  95%%区间 [%+.4f, %+.4f]"
      % (F.LAM_INV_TOL_LOG_TOTAL, sum(gain) / len(gain),
         gain[int(len(gain) * 0.025)], gain[int(len(gain) * 0.975)]))
# 按 |让球线| 分层复核
print("  分层复核（ΔLogLoss = off − 0.03，负=off 更优）:")
for tag, lo, hi in [("|v|=1", 1, 1.5), ("|v|≥2", 2, 9)]:
    s0 = [(p, a) for (p, a), r in zip(PRE[0.0], base) if lo <= abs(float(r["line"])) < hi]
    s3 = [(p, a) for (p, a), r in zip(PRE[0.03], base) if lo <= abs(float(r["line"])) < hi]
    if not s0: continue
    d = sum(ll(p, a) for p, a in s0) / len(s0) - sum(ll(p, a) for p, a in s3) / len(s3)
    print("    %-8s n=%-4d ΔLogLoss=%+.4f" % (tag, len(s0), d))

# ---- C4b. 同一批真实赛果反查「总进球水平」：老标定的靶子 ----
print("\n[C4b] 总进球水平检验：反解 λ 推出的大小球/BTTS 对真实比分打分（n=%d）" % len(base))
print("  %-8s %-11s %-11s %-11s %-11s" % ("tol", "O2.5-LogLoss", "O2.5-Brier", "BTTS-LL", "总进球MAE"))
for tol in TOLS:
    seq = PRE[tol]
    recs4 = [r for r in base]
    o25l = o25b = bt = mae = 0.0; cnt = 0
    for (pm, act), r in zip(seq, recs4):
        out = inv_and_pred(r, tol)
        if not out: continue
        _, inv = out
        mx = F.calc_score_matrix(inv["lambda_home"], inv["lambda_away"],
                                 rho=F.get_dixon_coles_rho(lg_of(r)), max_goals=10)
        p_over = sum(mx[i][j] for i in range(11) for j in range(11) if i + j > 2.5)
        p_btts = sum(mx[i][j] for i in range(11) for j in range(11) if i > 0 and j > 0)
        tot = r["gh"] + r["ga"]
        a_o = 1 if tot > 2.5 else 0
        a_b = 1 if (r["gh"] > 0 and r["ga"] > 0) else 0
        o25l += -math.log(max(1e-9, p_over if a_o else 1 - p_over))
        o25b += (p_over - a_o) ** 2
        bt += -math.log(max(1e-9, p_btts if a_b else 1 - p_btts))
        mae += abs(inv["lambda_home"] + inv["lambda_away"] - tot)
        cnt += 1
    print("  %-8s %-11.4f %-11.4f %-11.4f %-11.3f"
          % ("off" if tol == 0 else tol, o25l / cnt, o25b / cnt, bt / cnt, mae / cnt))
print("  （老标定 v5.9.6 说 tol=0.03 在此维度更优；看真实数据是否支持）")

# ---- C5. 双盘口联合拟合残差（市场内部自洽性） ----
print("\n[C5] 双盘口联合拟合：同时满足两条盘口的 (λh,λa) 是否存在 → 市场内部自洽性")
_fact = [math.factorial(i) for i in range(14)]
DJS = list(range(-10, 11)); KJS = list(range(0, 13))
LAM_GRID = [i * 0.1 for i in range(2, 33)]
POIS = {}
for l in LAM_GRID:
    e = math.exp(-l); POIS[l] = [e * l ** k / _fact[k] for k in KJS]
W = {}
for v in range(-4, 5):
    W[v] = [1.0 if d + v > 0 else (0.0 if d + v < 0 else 1.0) for d in DJS]
def pmf_diff(lh, la):
    ph, pa = POIS[lh], POIS[la]
    return [sum(ph[d + k] * pa[k] for k in KJS if 0 <= d + k < 13) for d in DJS]
def joint_err(v, t):
    out = []
    for lh in LAM_GRID:
        ph = POIS[lh]
        for la in LAM_GRID:
            pm = pmf_diff(lh, la)
            e = 0.0
            for k in range(2):
                wv = W[int(v[k])]
                e += (sum(pm[i] * wv[i] for i in range(21)) - t[k]) ** 2
            out.append((e, lh, la))
    return min(out)
errs = []
for r in pair_recs[:120]:
    v = float(r["line"])
    t = [devig_prop([float(x) for x in r["odds"][:3]])[0],
         devig_prop([float(x) for x in r["odds"][3:]])[0]]
    e, lh, la = joint_err((0, v), t)
    errs.append(math.sqrt(e))
se = sorted(errs)
print("  样本 %d 场  双盘联合拟合残差(概率单位): 均值=%.4f  中位=%.4f  P90=%.4f"
      % (len(errs), sum(errs) / len(errs), se[len(se) // 2], se[int(len(se) * 0.9)]))
print("  （残差小 = 两个盘口能用同一对 λ 解释 = 赛事定价内部自洽）")

# ============ D. IPF 强度链路混合权重 ============
print("\n" + "=" * 88)
print("D. IPF 强度链路 vs 市场 混合权重标定（训练 22-25 三赛季，测试本数据集）")
print("=" * 88)
def norm_lg(s):
    return " ".join(str(s).split())
train = []
for f in ["足球逐场比分_2022-23赛季.xlsx", "足球逐场比分_2023-24赛季.xlsx", "足球逐场比分_2024-25赛季.xlsx"]:
    d = read_xlsx(os.path.join(XL, f))
    rs = d["单场赛果明细"]; h = rs[0]; ix = {x: i for i, x in enumerate(h)}
    need = max(ix["赛事"], ix["主队"], ix["客队"], ix["全场比分(主-客)"])
    for r in rs[1:]:
        if len(r) <= need: continue
        sc = r[ix["全场比分(主-客)"]]
        if not isinstance(sc, str) or "-" not in sc: continue
        try: gh, ga = [int(x) for x in sc.split("-")]
        except Exception: continue
        train.append((norm_lg(r[ix["赛事"]]), str(r[ix["主队"]]), str(r[ix["客队"]]), gh, ga))
print("训练集:", len(train), "场 /", len(set(x[0] for x in train)), "联赛名")

SHRINK = 6.0
lgh = collections.defaultdict(lambda: [0.0, 0.0, 0])
for lg, h_, a_, gh, ga in train:
    s = lgh[lg]; s[0] += gh; s[1] += ga; s[2] += 1
sh_ = collections.Counter(); ch_ = collections.Counter(); nh = collections.Counter()
sa_ = collections.Counter(); ca_ = collections.Counter(); na = collections.Counter()
for lg, h_, a_, gh, ga in train:
    sh_[(lg, h_)] += gh; ch_[(lg, h_)] += ga; nh[(lg, h_)] += 1
    sa_[(lg, a_)] += ga; ca_[(lg, a_)] += gh; na[(lg, a_)] += 1

# 联赛场均（不是总数！）—— 之前用总数导致 λ 被 clip，模型退化为恒定 0-0
LGAVG = {lg: (s[0] / s[2], s[1] / s[2]) for lg, s in lgh.items()}

att2 = {}; dfn2 = {}; attA = {}; dfnH = {}
for (lg, t) in set(nh) | set(na):
    g = lgh.get(lg)
    if not g or g[2] < 30 or not g[0]: continue
    lha, laa = LGAVG[lg]
    kh, ka = nh[(lg, t)], na[(lg, t)]
    if kh:
        wh = kh / (kh + SHRINK)
        att2[(lg, t)] = wh * (sh_[(lg, t)] / kh / lha) + (1 - wh)
        dfn2[(lg, t)] = wh * (ch_[(lg, t)] / kh / laa) + (1 - wh)
    if ka:
        wa = ka / (ka + SHRINK)
        attA[(lg, t)] = wa * (sa_[(lg, t)] / ka / laa) + (1 - wa)
        dfnH[(lg, t)] = wa * (ca_[(lg, t)] / ka / lha) + (1 - wa)

LMAP = {"欧冠": "欧冠", "欧罗巴": "欧联", "韩K": "韩K1", "韩K1": "韩K1", "英联杯": "英联杯",
        "日联杯": "日联杯", "意大利杯": "意大利杯", "德国杯": "德国杯", "巴西杯": "巴西杯",
        "芬兰超级联赛": "芬兰超级联赛", "沙特职业联赛": "沙特职业联赛"}

# 赛事简称 → xlsx 全名（仅大联盟+洲际赛事队伍）
ALIAS = {
    "诺丁汉": "诺丁汉森林", "伍尔弗汉普顿": "狼队", "热刺": "托特纳姆热刺", "纽卡斯尔": "纽卡斯尔联",
    "维拉": "阿斯顿维拉", "布伦特": "布伦特福德", "伊普斯": "伊普斯维奇",
    "皇马": "皇家马德里", "巴萨": "巴塞罗那", "马竞": "马德里竞技", "毕尔巴鄂": "毕尔巴鄂竞技",
    "贝蒂斯": "皇家贝蒂斯", "巴伦西亚": "瓦伦西亚", "比利亚雷": "比利亚雷亚尔", "赫塔费": "赫塔菲",
    "拜仁": "拜仁慕尼黑", "莱比红牛": "RB莱比锡", "门兴": "门兴格拉德巴赫", "不来梅": "云达不莱梅",
    "弗洛西诺": "弗罗西诺内",
    "斯特拉斯": "斯特拉斯堡", "巴黎圣曼": "巴黎圣日耳曼", "格勒诺布": "格勒诺布尔", "阿纳西": "阿讷西",
    "阿尔克马": "阿尔克马尔", "SBV精英": "精英队", "福图纳": "福图纳锡塔德", "鹿斯巴达": "鹿特丹斯巴达",
    "阿尔梅勒": "阿尔梅勒城",
    "雅典AEK": "AEK雅典", "萨尔茨堡": "RB萨尔茨堡", "比尔森": "比尔森胜利", "贝红星": "贝尔格莱德红星",
    "萨迪纳摩": "萨格勒布迪纳摩", "加拉塔萨": "加拉塔萨雷", "斯拉维亚": "布拉格斯拉维亚",
    "费伦茨": "费伦茨瓦罗斯", "安德莱": "安德莱赫特", "特拉布宗": "特拉布宗体育",
    "布拉迪斯": "布拉迪斯拉发斯洛万", "里斯本": "葡萄牙体育",
}

def pick_lg(t, prefer):
    if (prefer, t) in att2 and (prefer, t) in attA:
        return prefer
    best, bk = 0, None
    for (l2, t2) in att2:
        if t2 == t:
            k = nh[(l2, t)] + na[(l2, t)]
            if k > best: best, bk = k, l2
    return bk

def model_probs(r):
    lgl = LMAP.get(r["league"], r["league"])
    th = ALIAS.get(r["home"], r["home"])
    ta = ALIAS.get(r["away"], r["away"])
    lgH = pick_lg(th, lgl)
    lgA = pick_lg(ta, lgl)
    if not lgH or not lgA: return None
    gH, gA = lgh.get(lgH), lgh.get(lgA)
    if not gH or not gA or gH[2] < 30 or gA[2] < 30: return None
    try:
        ah, dh = att2[(lgH, th)], dfn2[(lgH, th)]
        aa, da = attA[(lgA, ta)], dfnH[(lgA, ta)]
    except KeyError:
        return None
    lha_h, _ = LGAVG[lgH]        # 主队所在联赛场均主场进球
    _, laa_a = LGAVG[lgA]        # 客队所在联赛场均客场进球
    lam_h = max(0.15, min(5.5, lha_h * ah * da))
    lam_a = max(0.15, min(5.5, laa_a * aa * dh))
    if abs(lam_h + lam_a - 2.7) > 3.5: return None
    rho = F.get_dixon_coles_rho(lgH)
    p = F._dc_1x2_fast(lam_h, lam_a, rho)
    s = sum(p)
    return [x / s for x in p]

cov = [(r, pm, pf) for r, pm, o in mkt_recs if (pf := model_probs(r))]
nm = len(cov)
print("强度模型覆盖: %d/%d (%.0f%%)" % (nm, len(mkt_recs), nm / len(mkt_recs) * 100))
if nm >= 30:
    rm = sum(rps(pm, r["out12"]) for r, pm, pf in cov) / nm
    rf = sum(rps(pf, r["out12"]) for r, pm, pf in cov) / nm
    hm_ = sum(1 for r, pm, pf in cov if max(range(3), key=lambda i: pm[i]) == r["out12"]) / nm
    hf_ = sum(1 for r, pm, pf in cov if max(range(3), key=lambda i: pf[i]) == r["out12"]) / nm
    print("覆盖子集 n=%d | 市场 RPS=%.4f(命中%.1f%%) | 强度模型 RPS=%.4f(命中%.1f%%)"
          % (nm, rm, hm_ * 100, rf, hf_ * 100))

    def mix(pm, pf, w):
        v = [pm[i] ** (1 - w) * pf[i] ** w for i in range(3)]
        s = sum(v)
        return [x / s for x in v]

    print("\n%-6s %-9s %-9s" % ("w", "RPS", "命中"))
    curve = []
    for wi in range(0, 21):
        w = wi / 20
        rr = sum(rps(mix(pm, pf, w), r["out12"]) for r, pm, pf in cov) / nm
        curve.append((w, rr))
    for w, rr in curve:
        hh = sum(1 for r, pm, pf in cov if max(range(3), key=lambda i: mix(pm, pf, w)[i]) == r["out12"]) / nm
        print("%-6.2f %-9.4f %-9.1f%%" % (w, rr, hh * 100))
    bw = min(curve, key=lambda x: x[1])
    print("\nw* = %.2f (RPS %.4f) vs 纯市场 %.4f  改善 %+.2f%%" % (bw[0], bw[1], rm, (rm - bw[1]) / rm * 100))
    rng = random.Random(7)
    wins = collections.Counter()
    for _ in range(200):
        samp = [cov[rng.randrange(nm)] for _ in range(nm)]
        b2 = min(((w, sum(rps(mix(pm, pf, w), r["out12"]) for r, pm, pf in samp) / nm)
                  for w, _ in curve), key=lambda x: x[1])
        wins[b2[0]] += 1
    print("bootstrap 200 次 w* 分布:", dict(sorted(wins.items())))
