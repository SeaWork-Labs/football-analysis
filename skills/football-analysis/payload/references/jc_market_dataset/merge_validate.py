# -*- coding: utf-8 -*-
"""合并转录批次 -> 校验 -> 产出干净数据集 reference_dataset_v2.json"""
import io, os, sys, json, collections

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
BASE = os.path.dirname(os.path.abspath(__file__))

# v5.9.16：原实现只在 BASE 顶层找 raw_batch*.tsv，但转录文件实际放在 BASE/raw/ 下，
#   导致「原始行数: 0」→ 后续 len(full)=0 → ZeroDivisionError，脚本从未跑通。
#   现在优先扫 raw/ 子目录，找不到再回退顶层（保持对旧布局的兼容）。
# v5.9.16-publish：skillhub 平台不接受 .tsv 后缀，随包转录文件改为 .csv（内容仍是
#   竖线分隔的转录文本，不是真正的逗号 CSV）。这里两种后缀都认，本地 .tsv 与随包
#   .csv 都能跑，避免「换后缀就找不到原始数据」。
RAW_SUFFIX = (".tsv", ".csv")


def _is_raw(f):
    return f.startswith("raw_batch") and f.endswith(RAW_SUFFIX)


def _pick_raw_dir(base):
    cand = os.path.join(base, "raw")
    for d in (cand, base):
        if os.path.isdir(d) and any(_is_raw(f) for f in os.listdir(d)):
            return d
    return base


RAW_DIR = _pick_raw_dir(BASE)
print("转录目录:", os.path.relpath(RAW_DIR, BASE))

recs = []
for f in sorted(os.listdir(RAW_DIR)):
    if not _is_raw(f):
        continue
    for ln in io.open(os.path.join(RAW_DIR, f), encoding="utf-8-sig"):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        p = ln.split("|")
        if len(p) != 15:
            print("字段数错误:", f, ln[:60]); continue
        if p[0].strip() == "date":
            continue
        # line1 = 胜平负盘让球值(恒 0); line2 = 让球盘让球值(赛事口径: 负=主让, 正=主受让)
        recs.append(dict(date=p[0], code=p[1], league=p[2], kickoff=p[3],
                         home=p[4], away=p[5], score=p[6], line=p[11],
                         odds=[p[8], p[9], p[10], p[12], p[13], p[14]]))

print("原始行数:", len(recs))

# ── 去重：同一 date+code+home+away 保留赔率完整的一条 ──
def key(r): return (r["date"], r["code"], r["home"], r["away"])
def complete(r): return "NA" not in r["odds"] and "NA" not in (r["line"],)

best = {}
for r in recs:
    k = key(r)
    if k not in best or (complete(r) and not complete(best[k])):
        best[k] = r
print("去重后:", len(best))

rows = list(best.values())

# ── 校验 ──
bad = []
for r in rows:
    if r["score"] in ("NA", "") or "-" not in r["score"]:
        bad.append((r, "无比分")); continue
    try:
        gh, ga = [int(x) for x in r["score"].split("-")]
    except Exception:
        bad.append((r, "比分解析")); continue
    r["gh"], r["ga"] = gh, ga
    # 让球线取值合法性
    try:
        hv = float(r["line"])
        assert abs(hv) <= 4 and abs(hv - round(hv)) < 1e-9
    except Exception:
        bad.append((r, "让球线异常 %s" % r["line"])); continue
    # 分盘口校验：每行 3 个赔率过顶 ∈ [1.02, 1.40]
    if complete(r):
        o = [float(x) for x in r["odds"]]
        if min(o) < 1.02 or max(o) > 60:
            bad.append((r, "赔率越界 %s" % o)); continue
        ov1 = sum(1 / x for x in o[:3])
        ov2 = sum(1 / x for x in o[3:])
        if not (1.02 < ov1 < 1.40) or not (1.02 < ov2 < 1.40):
            bad.append((r, "过顶异常 %.3f/%.3f" % (ov1, ov2))); continue
        r["overround"] = (ov1 + ov2) / 2
        r["ok"] = True
    else:
        bad.append((r, "赔率未开售"))
rows = [r for r in rows if "gh" in r]
full = [r for r in rows if r.get("ok")]
print("有比分:", len(rows), " 赔率完整:", len(full))
print("\n剔除/待核 %d 条:" % len(bad))
for r, why in bad[:20]:
    print("  %s %s %s-%s  %s" % (r["date"], r["code"], r["home"], r["away"], why))

# ── 让球盘结果推导 ──
for r in full:
    gh, ga = r["gh"], r["ga"]
    r["out12"] = 0 if gh > ga else (1 if gh == ga else 2)   # 0主 1平 2客
    try:
        h = float(r["line"])
    except ValueError:
        continue
    adj = gh + h - ga   # 赛事口径：列值 v，主让为负，调整净胜 = d + v
    r["out_ah"] = 0 if adj > 0 else (1 if adj == 0 else 2)  # 让球后主胜/走/负

# ── 结构性自检：让球盘主胜概率必须相对胜平负盘向让球方向移动 ──
viol = 0
for r in full:
    p1 = [1 / float(x) for x in r["odds"][:3]]; s1 = sum(p1)
    p2 = [1 / float(x) for x in r["odds"][3:]]; s2 = sum(p2)
    a, b = p1[0] / s1, p2[0] / s2
    v = float(r["line"])
    if v < 0 and b >= a: viol += 1        # 主让球 → 主胜概率应下降
    if v > 0 and b <= a: viol += 1        # 主受让 → 主胜概率应上升
print("让球方向一致性违规: %d / %d (%.1f%%)" % (viol, len(full), viol / max(1, len(full)) * 100))

cnt = collections.Counter(r["league"] for r in full)
print("\n联赛分布:", dict(cnt.most_common()))
avg_over = sum(r["overround"] for r in full) / len(full)
print("平均赔率水平(过顶): %.4f" % avg_over)

json.dump(rows, io.open(os.path.join(BASE, "reference_dataset_v2.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n已写 reference_dataset_v2.json")

# CSV 版
# v5.9.16 / P2-7：列名 o1*/o2* → spf_*/rq_*。旧名像"初盘/终盘"，实际语义是
#   胜平负盘（spf = 胜平负）与让球盘（rq = 让球），极易被误读（football_calc 的
#   loader 与 calibrate 脚本曾因此踩坑）。旧列名兼容读取见 load_jc_market_dataset。
with io.open(os.path.join(BASE, "reference_dataset_v2.csv"), "w", encoding="utf-8-sig") as w:
    w.write("date,code,league,kickoff,home,away,score,ah_line,"
            "spf_h,spf_d,spf_a,rq_h,rq_d,rq_a,out12,out_ah\n")
    for r in rows:
        o = r["odds"] if complete(r) else ["NA"] * 6
        w.write(",".join([r["date"], r["code"], r["league"], r["kickoff"], r["home"],
                          r["away"], r["score"], r["line"]] + o +
                         [str(r.get("out12", "")), str(r.get("out_ah", ""))]) + "\n")
print("已写 reference_dataset_v2.csv")
