# -*- coding: utf-8 -*-
"""
用资料库提取的三方数据集（市场赔率 / 模型独立估计 / 实际赛果），
标定 v5.9.6 的混合权重 w*。

融合口径（与 v5.9.6 一致）：证据增量式 log-linear pool
    p ∝ market^(1-w) · model^w   （归一化）

评估：RPS（越低越好）/ LogLoss（越低越好）/ 方向命中率（越高越好）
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



def rps(p, act):
    """Ranked Probability Score for 3 outcomes"""
    c = [0.0, 0.0, 0.0]
    c[act] = 1.0
    cp = [sum(p[:i + 1]) for i in range(3)]
    cc = [sum(c[:i + 1]) for i in range(3)]
    return sum((cp[i] - cc[i]) ** 2 for i in range(3)) / 2.0


def ll(p, act):
    return -math.log(max(1e-9, p[act]))


def blend(mkt, mdl, w):
    if w <= 0:
        return list(mkt)
    if w >= 1:
        return list(mdl)
    lp = [(1 - w) * math.log(max(1e-9, a)) + w * math.log(max(1e-9, b))
          for a, b in zip(mkt, mdl)]
    m = max(lp)
    e = [math.exp(x - m) for x in lp]
    s = sum(e)
    return [x / s for x in e]


def evaluate(records, w):
    R = L = 0.0
    hit = 0
    for r in records:
        p = blend(r["market"], r["model"], w)
        a = r["result"]
        R += rps(p, a)
        L += ll(p, a)
        hit += 1 if max(range(3), key=lambda i: p[i]) == a else 0
    n = len(records)
    return {"rps": R / n, "ll": L / n, "hit": hit / n, "n": n}


# ---------- 分层 ----------
MAJOR = ("英超", "西甲", "德甲", "意甲", "法甲", "荷甲", "葡超", "英冠", "德乙", "挪超", "瑞超", "芬超", "苏超")
CUP = ("欧冠", "欧联", "欧罗巴", "解放者杯", "亚冠", "亚冠精英", "英联赛杯", "亚运男足", "美职")


def tier_of(r):
    lg = r.get("league") or ""
    for c in CUP:
        if c in lg:
            return "杯赛/跨国"
    for m in MAJOR:
        if m in lg:
            return "主流联赛"
    return "其他联赛"


def main():
    A = [r for r in D if r.get("grade") == "A" and r.get("market") and r.get("model")
         and r.get("result") is not None]
    print("=" * 92)
    print("混合权重标定 · 样本 = %d 场（A 级：赔率 + 模型独立估计 + 实际赛果齐全）" % len(A))
    print("=" * 92)

    byb = collections.Counter(r["batch"] for r in A)
    print("批次分布: %s" % dict(sorted(byb.items())))
    byt = collections.Counter(tier_of(r) for r in A)
    print("分层分布: %s" % dict(byt))
    print()

    print("%-8s %-10s %-10s %-10s %-10s" % ("w", "RPS", "LogLoss", "命中率", "相对w=0"))
    base = evaluate(A, 0.0)
    rows = []
    for i in range(0, 21):
        w = i / 20.0
        e = evaluate(A, w)
        rows.append((w, e))
        print("%-8.2f %-10.4f %-10.4f %-9.1f%% %+9.2f%%" % (
            w, e["rps"], e["ll"], e["hit"] * 100,
            (base["rps"] - e["rps"]) / base["rps"] * 100))

    print()
    bw = min(rows, key=lambda x: x[1]["rps"])
    bl = min(rows, key=lambda x: x[1]["ll"])
    print("RPS    最优 w* = %.2f  (RPS %.4f, 较 w=0 %+.2f%%, 命中 %.1f%%)" % (
        bw[0], bw[1]["rps"], (base["rps"] - bw[1]["rps"]) / base["rps"] * 100, bw[1]["hit"] * 100))
    print("LogLoss最优 w* = %.2f  (LL %.4f, 较 w=0 %+.2f%%)" % (
        bl[0], bl[1]["ll"], (base["ll"] - bl[1]["ll"]) / base["ll"] * 100))

    # ---------- 分层 ----------
    print("\n" + "=" * 92)
    print("分层标定")
    print("=" * 92)
    print("%-12s %-6s %-8s %-24s %-8s" % ("层", "n", "w*(RPS)", "RPS @w* vs @w=0", "命中@w*"))
    for tier in ("主流联赛", "杯赛/跨国", "其他联赛"):
        sub = [r for r in A if tier_of(r) == tier]
        if len(sub) < 5:
            print("%-12s %-6d %-8s %-24s %-8s" % (tier, len(sub), "—", "样本不足", "—"))
            continue
        b0 = evaluate(sub, 0.0)
        cand = [(w, evaluate(sub, w)) for w in [i / 20.0 for i in range(21)]]
        bw = min(cand, key=lambda x: x[1]["rps"])
        print("%-12s %-6d %-8.2f %-24s %-8s" % (
            tier, len(sub), bw[0],
            "%.4f vs %.4f (%+.1f%%)" % (bw[1]["rps"], b0["rps"],
                                        (b0["rps"] - bw[1]["rps"]) / b0["rps"] * 100),
            "%.1f%%" % (bw[1]["hit"] * 100)))

    # ---------- Bootstrap 稳定性 ----------
    print("\n" + "=" * 92)
    print("Bootstrap 稳定性（重抽样 400 次，看 w* 的分布）")
    print("=" * 92)
    random.seed(20260923)
    ws = []
    for _ in range(400):
        s = [A[random.randrange(len(A))] for _ in range(len(A))]
        cand = [(w, evaluate(s, w)) for w in [i / 20.0 for i in range(21)]]
        ws.append(min(cand, key=lambda x: x[1]["rps"])[0])
    ws.sort()
    cnt = collections.Counter(ws)
    print("w* 分布: %s" % dict(sorted(cnt.items())))
    print("中位数 %.2f | 四分位 [%.2f, %.2f] | 90%%区间 [%.2f, %.2f]" % (
        ws[len(ws) // 2], ws[len(ws) // 4], ws[3 * len(ws) // 4],
        ws[int(len(ws) * 0.05)], ws[int(len(ws) * 0.95)]))

    # ---------- 人工融合(fused)对照 ----------
    F = [r for r in D if r.get("fused") and r.get("result") is not None
         and r.get("market") and r.get("model")]
    if F:
        print("\n" + "=" * 92)
        print("对照：0918 批次人工「独立估计」 vs 公式融合（n=%d）" % len(F))
        print("=" * 92)
        rf = rl = 0.0
        hf = 0
        for r in F:
            rf += rps(r["fused"], r["result"])
            rl += ll(r["fused"], r["result"])
            hf += 1 if max(range(3), key=lambda i: r["fused"][i]) == r["result"] else 0
        n = len(F)
        for w in (0.0, bw[0], 0.30):
            e = evaluate(F, w)
            print("  公式 w=%.2f : RPS %.4f | LL %.4f | 命中 %.1f%%" % (w, e["rps"], e["ll"], e["hit"] * 100))
        print("  人工独立估计 : RPS %.4f | LL %.4f | 命中 %.1f%%" % (rf / n, rl / n, hf / n * 100))
        # 反解人工融合隐含的 w
        best = None
        for i in range(101):
            w = i / 100.0
            d = sum(abs(a - b) for r in F for a, b in zip(blend(r["market"], r["model"], w), r["fused"]))
            if best is None or d < best[1]:
                best = (w, d)
        print("  → 人工融合隐含 w ≈ %.2f（与公式融合的最小绝对差）" % best[0])

    print("\n" + "=" * 92)
    print("注：n=%d 为小样本，w* 的点估计不精确；请以 bootstrap 区间判断量级而非取点值。" % len(A))
    print("=" * 92)


if __name__ == "__main__":
    main()
