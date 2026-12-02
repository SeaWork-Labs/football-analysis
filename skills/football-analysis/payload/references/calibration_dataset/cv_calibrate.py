# -*- coding: utf-8 -*-
"""
留一交叉验证（LOOCV）：检验「偏好-低偏好偏差校正」是否真的有效，还是全样本过拟合。

做法：对每场 i，用「除 i 外的所有场次」拟合校正量，再预测 i。
对照组：
  A 纯市场            w=0
  B 纯模型（未校正）  w=1
  C 模型+LOO偏差校正   w=1
  D 市场 × 校正模型    扫描 w
"""
import io, os, json, math, random, sys, collections

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
BASE = os.path.dirname(os.path.abspath(__file__))
D = json.load(io.open(os.path.join(BASE, "triple_dataset.json"), encoding='utf-8'))

# v5.9.16 / P2-6：数据集中的 model 列已改名 model_legacy_v2_9 ——
#   它是旧版 v2.9.x 基本面链路的产物，与当前模型（v5.9.16）平均最大差 15.4pp
#   （中位 15.1pp），保留仅为复现历史标定结论，**不可当作当前模型基线**。
#   此处做键名兼容映射，本文件下方全部分析代码无需改动。
for _r in D:
    if "model_legacy_v2_9" in _r and "model" not in _r:
        _r["model"] = _r["model_legacy_v2_9"]

A = [r for r in D if r.get("grade") == "A" and r.get("market") and r.get("model")
     and r.get("result") is not None]
N = len(A)


def rpsv(p, act):
    c = [0, 0, 0]; c[act] = 1
    cp = [sum(p[:i + 1]) for i in range(3)]
    cc = [sum(c[:i + 1]) for i in range(3)]
    return sum((cp[i] - cc[i]) ** 2 for i in range(3)) / 2.0


def llv(p, act):
    return -math.log(max(1e-9, p[act]))


def blend(m, d, w):
    if w <= 0: return list(m)
    if w >= 1: return list(d)
    lp = [(1 - w) * math.log(max(1e-9, a)) + w * math.log(max(1e-9, b)) for a, b in zip(m, d)]
    mx = max(lp); e = [math.exp(x - mx) for x in lp]; s = sum(e)
    return [x / s for x in e]


# ---------- LOO 校正：每场用其余场次估计 shift ----------
# 两种校正器：
#  (a) 常量 log-shift（3 个自由度）
#  (b) 线性：log 偏差 = a + b·(市场 log-概率)（6 个自由度）——捕捉 favourite-longshot 斜率
def fit_shift_const(train):
    n = len(train)
    out = []
    for i in range(3):
        km = sum(math.log(max(1e-9, r["market"][i])) for r in train) / n
        dm = sum(math.log(max(1e-9, r["model"][i])) for r in train) / n
        out.append(km - dm)
    return out


def apply_shift(mdl, sh):
    v = [math.exp(math.log(max(1e-9, mdl[i])) + sh[i]) for i in range(3)]
    s = sum(v)
    return [x / s for x in v]


def fit_shift_linear(train):
    """对每个分量 i：log(market_i) - log(model_i) ≈ a_i + b_i * log(market_i)"""
    par = []
    for i in range(3):
        xs, ys = [], []
        for r in train:
            xs.append(math.log(max(1e-9, r["market"][i])))
            ys.append(math.log(max(1e-9, r["market"][i])) - math.log(max(1e-9, r["model"][i])))
        n = len(xs)
        mx = sum(xs) / n; my = sum(ys) / n
        sxx = sum((x - mx) ** 2 for x in xs) or 1e-9
        sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        b = sxy / sxx
        par.append((my - b * mx, b))
    return par


def apply_linear(mdl, mkt, par):
    v = []
    for i in range(3):
        corr = par[i][0] + par[i][1] * math.log(max(1e-9, mkt[i]))
        v.append(math.exp(math.log(max(1e-9, mdl[i])) + corr))
    s = sum(v)
    return [x / s for x in v]


def loo(kind):
    preds = []
    for i in range(N):
        train = [A[j] for j in range(N) if j != i]
        if kind == "const":
            p = apply_shift(A[i]["model"], fit_shift_const(train))
        elif kind == "linear":
            p = apply_linear(A[i]["model"], A[i]["market"], fit_shift_linear(train))
        else:
            p = list(A[i]["model"])
        preds.append(p)
    return preds


print("=" * 96)
print("留一交叉验证（LOOCV）· n=%d —— 检验偏差校正是否过拟合" % N)
print("=" * 96)

P_RAW = loo("raw")
P_CON = loo("const")
P_LIN = loo("linear")


def score(preds):
    R = L = 0.0; h = 0
    for r, p in zip(A, preds):
        R += rpsv(p, r["result"]); L += llv(p, r["result"])
        h += 1 if max(range(3), key=lambda i: p[i]) == r["result"] else 0
    return {"rps": R / N, "ll": L / N, "hit": h / N}


print("\n%-26s %-10s %-10s %-10s" % ("口径（模型侧 LOO 校正）", "RPS", "LogLoss", "命中率"))
s_raw = score(P_RAW); s_con = score(P_CON); s_lin = score(P_LIN)
e0 = score([list(r["market"]) for r in A])
print("%-26s %-10.4f %-10.4f %-9.1f%%" % ("纯市场（基准）", e0["rps"], e0["ll"], e0["hit"] * 100))
print("%-26s %-10.4f %-10.4f %-9.1f%%" % ("纯模型·未校正", s_raw["rps"], s_raw["ll"], s_raw["hit"] * 100))
print("%-26s %-10.4f %-10.4f %-9.1f%%" % ("模型·常量log校正", s_con["rps"], s_con["ll"], s_con["hit"] * 100))
print("%-26s %-10.4f %-10.4f %-9.1f%%" % ("模型·线性FLB校正", s_lin["rps"], s_lin["ll"], s_lin["hit"] * 100))

print("\n→ 校正的真实（out-of-sample）增益：")
for lab, s in (("常量校正", s_con), ("线性FLB校正", s_lin)):
    print("   %s: RPS %.4f→%.4f (%+.1f%%) | 距市场基准还差 %.4f" % (
        lab, s_raw["rps"], s["rps"], (s_raw["rps"] - s["rps"]) / s_raw["rps"] * 100,
        s["rps"] - e0["rps"]))

# ---------- 校正后扫描 w ----------
print("\n" + "=" * 96)
print("LOO 校正后的模型 × 市场：扫描 w（这才是可信的 w*）")
print("=" * 96)
print("%-8s %-22s %-22s" % ("w", "常量校正模型", "线性FLB校正模型"))
best = []
for i in range(21):
    w = i / 20.0
    sc = score([blend(r["market"], p, w) for r, p in zip(A, P_CON)])
    sl = score([blend(r["market"], p, w) for r, p in zip(A, P_LIN)])
    best.append((w, sc["rps"], sl["rps"]))
    print("%-8.2f %-22s %-22s" % (w, "%.4f (命中%.0f%%)" % (sc["rps"], sc["hit"] * 100),
                                  "%.4f (命中%.0f%%)" % (sl["rps"], sl["hit"] * 100)))
bc = min(best, key=lambda x: x[1]); bl = min(best, key=lambda x: x[2])
print("\n→ 常量校正：w* = %.2f (RPS %.4f, 较 w=0 %+.2f%%)" % (
    bc[0], bc[1], (best[0][1] - bc[1]) / best[0][1] * 100))
print("→ 线性校正：w* = %.2f (RPS %.4f, 较 w=0 %+.2f%%)" % (
    bl[0], bl[2], (best[0][2] - bl[2]) / best[0][2] * 100))

# ---------- Bootstrap：w* 的置信区间（线性校正口径） ----------
print("\n" + "=" * 96)
print("Bootstrap（400 次）· w* 稳定性")
print("=" * 96)
random.seed(20260923)
ws = []
for _ in range(400):
    idx = [random.randrange(N) for _ in range(N)]
    subA = [A[i] for i in idx]
    subP = [P_LIN[i] for i in idx]
    cand = []
    for k in range(21):
        w = k / 20.0
        R = sum(rpsv(blend(r["market"], p, w), r["result"]) for r, p in zip(subA, subP))
        cand.append((R, w))
    ws.append(min(cand)[1])
ws.sort()
c = collections.Counter(ws)
print("w* 分布: %s" % dict(sorted(c.items())))
print("中位数 %.2f | 四分位 [%.2f, %.2f] | 90%%区间 [%.2f, %.2f] | w*=0 占比 %.0f%%" % (
    ws[len(ws) // 2], ws[len(ws) // 4], ws[3 * len(ws) // 4],
    ws[int(len(ws) * .05)], ws[int(len(ws) * .95)],
    c[0.0] / len(ws) * 100))
