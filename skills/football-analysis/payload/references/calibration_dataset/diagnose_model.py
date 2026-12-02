# -*- coding: utf-8 -*-
"""
诊断：模型链路 vs 市场的偏差结构。
关键问题——模型的误差是「无信息的随机噪声」（→ w*=0，混合无用）
还是「可修正的系统性偏差」（→ 应先校准，校准后 w 可能转正）？

分析：
 1. 按市场主胜档位分桶，看模型-市场的平均偏差（是否有 favourite-longshot 结构）
 2. 按分歧大小分层，看不同 w 的收益（分歧大时模型是否有信息）
 3. 偏差修正后再标定 w（去掉主胜/平局/客胜各自的均值偏差）
 4. 可靠性曲线（模型概率分桶 vs 实际频率）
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


def rps(p, act):
    c = [0.0, 0.0, 0.0]; c[act] = 1.0
    cp = [sum(p[:i + 1]) for i in range(3)]
    cc = [sum(c[:i + 1]) for i in range(3)]
    return sum((cp[i] - cc[i]) ** 2 for i in range(3)) / 2.0


def ll(p, act):
    return -math.log(max(1e-9, p[act]))


def blend(mkt, mdl, w):
    if w <= 0: return list(mkt)
    if w >= 1: return list(mdl)
    lp = [(1 - w) * math.log(max(1e-9, a)) + w * math.log(max(1e-9, b)) for a, b in zip(mkt, mdl)]
    m = max(lp); e = [math.exp(x - m) for x in lp]; s = sum(e)
    return [x / s for x in e]


def ev(recs, w, key_m="market", key_d="model"):
    R = L = 0.0; h = 0
    for r in recs:
        p = blend(r[key_m], r[key_d], w); a = r["result"]
        R += rps(p, a); L += ll(p, a)
        h += 1 if max(range(3), key=lambda i: p[i]) == a else 0
    n = max(1, len(recs))
    return {"rps": R / n, "ll": L / n, "hit": h / n, "n": len(recs)}


def bestw(recs):
    c = [(w, ev(recs, w)) for w in [i / 20.0 for i in range(21)]]
    return min(c, key=lambda x: x[1]["rps"])


print("=" * 96)
print("模型链路偏差诊断 · n=%d" % len(A))
print("=" * 96)

# ---------- 1. 按市场主胜档位看偏差 ----------
print("\n【1】模型 − 市场 的平均偏差（按市场主胜概率分桶）")
print("%-16s %-5s %-9s %-9s %-9s %-10s" % ("市场主胜档", "n", "Δ主胜pp", "Δ平局pp", "Δ客胜pp", "实际主胜率"))
buckets = [(0, .35), (.35, .50), (.50, .65), (.65, 1.01)]
for lo, hi in buckets:
    sub = [r for r in A if lo <= r["market"][0] < hi]
    if not sub:
        continue
    n = len(sub)
    dh = sum(r["model"][0] - r["market"][0] for r in sub) / n * 100
    dd = sum(r["model"][1] - r["market"][1] for r in sub) / n * 100
    da = sum(r["model"][2] - r["market"][2] for r in sub) / n * 100
    act = sum(1 for r in sub if r["result"] == 0) / n * 100
    print("%-16s %-5d %+8.1f %+8.1f %+8.1f %9.0f%%" % (
        "%.0f-%.0f%%" % (lo * 100, min(hi, 1) * 100), n, dh, dd, da, act))

tot_dh = sum(r["model"][0] - r["market"][0] for r in A) / len(A) * 100
tot_dd = sum(r["model"][1] - r["market"][1] for r in A) / len(A) * 100
tot_da = sum(r["model"][2] - r["market"][2] for r in A) / len(A) * 100
print("%-16s %-5d %+8.1f %+8.1f %+8.1f" % ("【全样本】", len(A), tot_dh, tot_dd, tot_da))
print("→ 偏差是否随偏好程度单调变化（favourite-longshot 结构）？见上表 Δ主胜pp 列")

# ---------- 2. 按分歧大小分层 ----------
print("\n【2】按「模型 vs 市场」分歧大小分层，看不同权重的收益")
print("%-14s %-5s %-8s %-22s %-8s" % ("|分歧|档", "n", "w*(RPS)", "RPS@w* vs @w=0", "命中@w*"))
for lo, hi, lab in [(0, 8, "<8pp 小分歧"), (8, 15, "8-15pp 中"), (15, 99, ">15pp 大分歧")]:
    sub = [r for r in A if lo <= abs(r["model"][0] - r["market"][0]) * 100 < hi]
    if len(sub) < 3:
        print("%-14s %-5d %-8s %-22s %-8s" % (lab, len(sub), "—", "样本不足", "—"))
        continue
    b0 = ev(sub, 0.0); w, bw = bestw(sub)
    print("%-14s %-5d %-8.2f %-22s %-8s" % (
        lab, len(sub), w,
        "%.4f vs %.4f (%+.1f%%)" % (bw["rps"], b0["rps"], (b0["rps"] - bw["rps"]) / b0["rps"] * 100),
        "%.0f%%" % (bw["hit"] * 100)))

# ---------- 3. 偏差修正后再标定 ----------
print("\n【3】先做偏差修正（各分量减去平均 log 偏差），再标定 w")
# 在 log 空间做加性修正，使模型的 log-概率均值与市场的对齐
lm = [math.log(max(1e-9, r["model"][i])) for r in A for i in range(3)]
km = [math.log(max(1e-9, r["market"][i])) for r in A for i in range(3)]
shift = [sum(km[i::3]) / len(A) - sum(lm[i::3]) / len(A) for i in range(3)]
print("   log 空间修正量 (主/平/客): %s" % ["%+.3f" % s for s in shift])

for r in A:
    v = [math.exp(math.log(max(1e-9, r["model"][i])) + shift[i]) for i in range(3)]
    s = sum(v)
    r["model_cal"] = [x / s for x in v]

print("\n%-8s %-10s %-10s %-10s" % ("w", "RPS(修正后)", "LogLoss", "命中率"))
cand = [(w, ev(A, w, key_d="model_cal")) for w in [i / 20.0 for i in range(21)]]
b0c = ev(A, 0.0)
for w, e in cand:
    print("%-8.2f %-10.4f %-10.4f %-9.1f%%" % (w, e["rps"], e["ll"], e["hit"] * 100))
wc, ec = min(cand, key=lambda x: x[1]["rps"])
print("→ 偏差修正后 w* = %.2f（RPS %.4f，较 w=0 %+.2f%%）" % (
    wc, ec["rps"], (b0c["rps"] - ec["rps"]) / b0c["rps"] * 100))

# ---------- 4. 可靠性曲线 ----------
print("\n【4】可靠性：模型 vs 市场，按预测概率分桶对照实际频率")
print("%-12s %-14s %-14s %-14s %-14s" % ("预测区间", "市场n", "市场实际率", "模型n", "模型实际率"))
for lo, hi in [(0, .20), (.20, .40), (.40, .60), (.60, .80), (.80, 1.01)]:
    ms = [r for r in A if lo <= r["market"][0] < hi]
    ds = [r for r in A if lo <= r["model"][0] < hi]
    mf = (sum(1 for r in ms if r["result"] == 0) / len(ms) * 100) if ms else float('nan')
    df = (sum(1 for r in ds if r["result"] == 0) / len(ds) * 100) if ds else float('nan')
    print("%-12s %-14d %-13.0f%% %-14d %-13.0f%%" % (
        "%.0f-%.0f%%" % (lo * 100, min(hi, 1) * 100), len(ms), mf, len(ds), df))

# ---------- 5. 三方对照汇总 ----------
print("\n【5】三方孰优（全样本 A 级 n=%d）" % len(A))
for lab, key in (("纯市场(w=0)", None), ("纯模型(w=1)", None)):
    pass
e0 = ev(A, 0.0); e1 = ev(A, 1.0)
print("  纯市场  : RPS %.4f | LL %.4f | 命中 %.1f%%" % (e0["rps"], e0["ll"], e0["hit"] * 100))
print("  纯模型  : RPS %.4f | LL %.4f | 命中 %.1f%%" % (e1["rps"], e1["ll"], e1["hit"] * 100))
ec1 = ev(A, 1.0, key_d="model_cal")
print("  校准模型: RPS %.4f | LL %.4f | 命中 %.1f%%" % (ec1["rps"], ec1["ll"], ec1["hit"] * 100))
print()

json.dump([{k: v for k, v in r.items() if k != "fused"} for r in A],
          io.open(os.path.join(BASE, "calibrated_A.json"), "w", encoding='utf-8'),
          ensure_ascii=False, indent=1)
print("已写出 calibrated_A.json")
