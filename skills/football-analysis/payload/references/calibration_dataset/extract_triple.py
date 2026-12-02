# -*- coding: utf-8 -*-
"""
从 WorkBuddy 资料库导出的 football_* 文档 XML 中，提取「赔率 / 市场隐含 / 模型估计 / 实际赛果」
四方配对数据集，用于标定 v5.9.6 的混合权重 w*。

产出：triple_dataset.json / triple_dataset.csv
字段：batch(批次) | code(编号) | league | home | away | oh/od/oa | market[3] | model_legacy_v2_9[3] | fused[3] | gh/ga | result
     （v5.9.16 / P2-6：原字段名 model 已改名 model_legacy_v2_9，见下方写出前重命名）
"""
import io, os, re, json, sys, csv

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(BASE, "docs")


# ---------- XML → 表格 ----------
def tables(fname):
    p = os.path.join(DOCS, fname + ".xml")
    s = io.open(p, encoding='utf-8').read()
    out = []
    for m in re.finditer(r'<Table\b.*?</Table>', s, re.S):
        blk = m.group(0)
        rows = []
        for rm in re.finditer(r'<TableRow\b.*?</TableRow>', blk, re.S):
            cells = []
            for cm in re.finditer(r'<TableCell\b.*?</TableCell>', rm.group(0), re.S):
                t = re.sub(r'<[^>]+>', '', cm.group(0))
                t = t.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
                cells.append(' '.join(t.split()).strip())
            rows.append(cells)
        if rows:
            out.append(rows)
    return out


def rows_of(t):
    """表 → (header, data_rows)；自动对齐列数"""
    hdr = t[0]
    data = []
    for r in t[1:]:
        if len(r) < len(hdr):
            r = r + [''] * (len(hdr) - len(r))
        data.append(r[:len(hdr)])
    return hdr, data


def col(hdr, *keys):
    """按关键词找列号"""
    for k in keys:
        for i, h in enumerate(hdr):
            if k in h:
                return i
    return None


# ---------- 解析小工具 ----------
def parse_probs(txt):
    """'62.3 / 22.4 / 15.3' | '62.3/22.4/15.3' | '47.7% 21.9% 30.4%' → [0.623,...]"""
    if not txt:
        return None
    nums = re.findall(r'(\d+(?:\.\d+)?)\s*%?', txt)
    if len(nums) < 3:
        return None
    v = [float(x) for x in nums[:3]]
    if max(v) > 1.5:                      # 百分比形式
        v = [x / 100 for x in v]
    s = sum(v)
    if s <= 0 or abs(s - 1) > 0.35:       # 明显不归一 → 仍返回原始（调用方决定）
        return [x / s for x in v]
    return v


def parse_odds(txt):
    """'1.42' / '3.05/3.65/2.10' → (oh, od, oa)"""
    if not txt:
        return None
    nums = re.findall(r'\d+(?:\.\d+)?', txt)
    if len(nums) < 3:
        return None
    v = [float(x) for x in nums[:3]]
    if not all(1.0 < x < 100 for x in v):
        return None
    return tuple(v)


def devig(oh, od, oa):
    s = 1 / oh + 1 / od + 1 / oa
    return [1 / oh / s, 1 / od / s, 1 / oa / s]


def parse_score(txt):
    """'1-0 半0:0' | '2-0' | '5-1 半1:0' → (gh, ga)"""
    if not txt:
        return None
    m = re.search(r'(\d+)\s*[-–—]\s*(\d+)', txt)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def norm_code(c):
    """'周二006' / '006' / '周六007' → '006'"""
    m = re.search(r'(\d{3})', str(c))
    return m.group(1) if m else None


# ---------- 主存储 ----------
REC = {}          # (batch, code) -> dict
CONFLICT = []     # 对位冲突（同一编号来自不同表时对不上）


def teams_of(s):
    if not s:
        return []
    t = re.split(r'\s*(?:vs|VS|Vs)\s*', s)
    return [x.strip('（）() ') for x in t if x.strip()]


def same_match(a, b):
    """两个对阵串是否指同一场（容忍队名简写/后缀）"""
    ta, tb = teams_of(a), teams_of(b)
    if len(ta) < 2 or len(tb) < 2:
        return True                       # 信息不足，不判冲突
    for x in ta:
        for y in tb:
            if x[:2] and x[:2] in y or (y[:2] and y[:2] in x):
                return True
    return False


def put(batch, code, **kw):
    code = norm_code(code)
    if not code:
        return
    k = (batch, code)
    r = REC.setdefault(k, {"batch": batch, "code": code})
    for kk, vv in kw.items():
        if vv is None:
            continue
        if kk == "matchup" and r.get("matchup") and not same_match(r["matchup"], vv):
            CONFLICT.append((batch, code, r["matchup"], vv))
            continue                      # 冲突：保留先到的，不覆盖
        if kk not in r or r[kk] is None:
            r[kk] = vv


# =========================================================
# 批次 1：0918 周五（001-014）
# =========================================================
def batch_0918():
    # --- 赔率 ---
    # 001: 机制表 T0，「胜平负」行
    t = tables("0918_pred_周五001")[0]
    hdr, data = rows_of(t)
    for r in data:
        if '胜平负' in r[0]:
            o = parse_odds(' / '.join(r[1:4]))
            if o:
                put("0918", "001", oh=o[0], od=o[1], oa=o[2])
            mk = parse_probs(r[4] if len(r) > 4 else '')
            if mk:
                put("0918", "001", market=mk)
    # 001: T5 口径表 → 模型 / 独立估计
    t = tables("0918_pred_周五001")[5]
    hdr, data = rows_of(t)
    for r in data:
        p = parse_probs(' / '.join(r[1:4]))
        if not p:
            continue
        if '模型' in r[0]:
            put("0918", "001", model=p)
        elif '独立' in r[0]:
            put("0918", "001", fused=p)
        elif '市场' in r[0]:
            put("0918", "001", market=p)

    # 002-004 / 005-007: T0 赔率表 + T2 模型/市场
    for fn in ("0918_pred_周五002-004", "0918_pred_周五005-007"):
        ts = tables(fn)
        hdr, data = rows_of(ts[0])
        io_ = col(hdr, '主胜'); id_ = col(hdr, '平'); ia = col(hdr, '客胜')
        for r in data:
            o = parse_odds('%s/%s/%s' % (r[io_], r[id_], r[ia]))
            if o:
                put("0918", r[0], league=r[1], home=r[2], away=r[3],
                    oh=o[0], od=o[1], oa=o[2], market=devig(*o))
        hdr, data = rows_of(ts[2])
        for r in data:
            mdl = parse_probs(r[1]); mkt = parse_probs(r[2])
            put("0918", r[0], model=mdl)
            if mkt:
                put("0918", r[0], market=mkt)

    # 008-010: T0 胜平负列合一 + T1 模型/市场
    ts = tables("0918_pred_周五008-010")
    hdr, data = rows_of(ts[0])
    ic = col(hdr, '胜平负')
    for r in data:
        o = parse_odds(r[ic])
        if o:
            put("0918", r[0], league=r[1], home=r[2], away=r[3],
                oh=o[0], od=o[1], oa=o[2], market=devig(*o))
    hdr, data = rows_of(ts[1])
    for r in data:
        put("0918", r[0], model=parse_probs(r[1]))
        mk = parse_probs(r[2])
        if mk:
            put("0918", r[0], market=mk)

    # --- 台账：独立估计 + 赛果 ---
    hdr, data = rows_of(tables("0918_pred_复盘台账")[0])
    ic = col(hdr, '独立估计'); isc = col(hdr, '赛果'); ilg = col(hdr, '联赛'); im = col(hdr, '对阵')
    for r in data:
        put("0918", r[0], fused=parse_probs(r[ic]), league=r[ilg], matchup=r[im])
        sc = parse_score(r[isc])
        if sc:
            put("0918", r[0], gh=sc[0], ga=sc[1])


# =========================================================
# 批次 2：0915 周二 006-014
# =========================================================
def batch_0915b():
    ts = tables("0915_pred_周二006-014")
    hdr, data = rows_of(ts[0])
    io_ = col(hdr, '欧均赔率')
    for r in data:
        o = parse_odds(r[io_])
        if o:
            put("0915", r[0], league=r[1], matchup=r[2], oh=o[0], od=o[1], oa=o[2], market=devig(*o))
    hdr, data = rows_of(ts[1])
    im = col(hdr, '模型'); ik = col(hdr, '市场隐含')
    for r in data:
        put("0915", r[0], model=parse_probs(r[im]))
        if ik is not None:
            put("0915", r[0], market=parse_probs(r[ik]))


def review_0915():
    """周二006-014 赛果"""
    ts = tables("0915_review_周二9场")
    for t in ts:
        hdr, data = rows_of(t)
        ic = col(hdr, '编号')
        if ic is None:
            continue
        isc = col(hdr, '比分')
        if isc is None:
            continue
        for r in data:
            sc = parse_score(r[isc])
            if sc:
                put("0915", r[ic], gh=sc[0], ga=sc[1])
        return


# =========================================================
# 批次 3：0914 周一（002-012）→ 赛果在 0915_review_周一11场
# =========================================================
def batch_0914():
    ts = tables("0914_pred_周一11场")
    hdr, data = rows_of(ts[0])
    io_ = col(hdr, '欧均赔率')
    for r in data:
        o = parse_odds(r[io_])
        if o:
            put("0914", r[0], matchup=r[1], oh=o[0], od=o[1], oa=o[2], market=devig(*o))
    hdr, data = rows_of(ts[1])
    im = col(hdr, '模型')
    for r in data:
        put("0914", r[0], model=parse_probs(r[im]))

    hdr, data = rows_of(tables("0915_review_周一11场")[1])
    ic = col(hdr, '编号'); isc = col(hdr, '实际')
    for r in data:
        sc = parse_score(r[isc])
        if sc:
            put("0914", r[ic], gh=sc[0], ga=sc[1])


# =========================================================
# 批次 4：0916 周三 004-017（模型 + 赛果，赔率缺）
# =========================================================
def batch_0916():
    hdr, data = rows_of(tables("0916_pred_周三004-017")[3])
    im = col(hdr, '模型概率'); isc = col(hdr, '实际比分'); imt = col(hdr, '对阵')
    for r in data:
        put("0916", r[0], matchup=r[imt], model=parse_probs(r[im]))
        sc = parse_score(r[isc])
        if sc:
            put("0916", r[0], gh=sc[0], ga=sc[1])


# =========================================================
# 批次 5：0917 周四（赔率 + 模型主胜 + 市场主胜）
# =========================================================
def batch_0917():
    for fn in ("0917_pred_周四006-008", "0917_pred_周四009-011"):
        hdr, data = rows_of(tables(fn)[0])
        ih = col(hdr, '主胜'); idr = col(hdr, '平'); ia = col(hdr, '客胜')
        imk = col(hdr, '市场主胜'); imd = col(hdr, '模型主胜')
        ilg = col(hdr, '联赛'); ihm = col(hdr, '主队'); iaw = col(hdr, '客队')
        for r in data:
            o = parse_odds('%s/%s/%s' % (r[ih], r[idr], r[ia]))
            if o:
                kw = {"oh": o[0], "od": o[1], "oa": o[2], "market": devig(*o)}
                if ilg is not None:
                    kw["league"] = r[ilg]
                if ihm is not None:
                    kw["home"], kw["away"] = r[ihm], r[iaw]
                put("0917", r[0], **kw)
            if imd is not None:
                v = parse_probs(r[imd])
                if v:
                    put("0917", r[0], model_home=v[0])
    # 003-005：T0 对阵/联赛；T1 编号 ‖ 胜平负 ‖ 市场去水 ‖ 模型
    ts3 = tables("0917_pred_周四003-005")
    hdr, data = rows_of(ts3[0])
    for r in data:
        put("0917", r[0], league=r[1], matchup=r[2])
    hdr, data = rows_of(ts3[1])
    io_ = col(hdr, '胜平负'); imk = col(hdr, '市场去水'); imd = col(hdr, '模型')
    for r in data:
        o = parse_odds(r[io_])
        if o:
            put("0917", r[0], oh=o[0], od=o[1], oa=o[2])
        put("0917", r[0], market=parse_probs(r[imk]), model=parse_probs(r[imd]))
    # 赛果
    hdr, data = rows_of(tables("0918_review_周四003-011")[0])
    ic = col(hdr, '编号'); isc = col(hdr, '结果'); ilg = col(hdr, '赛事')
    for r in data:
        sc = parse_score(r[isc])
        if sc:
            kw = {"gh": sc[0], "ga": sc[1]}
            if ilg is not None:
                kw["league"] = r[ilg]
            put("0917", r[ic], **kw)


def main():
    for f in (batch_0918, batch_0915b, review_0915, batch_0914, batch_0916, batch_0917):
        try:
            f()
        except Exception as e:
            print("[WARN] %s: %s" % (f.__name__, e))

    out = []
    for k in sorted(REC):
        r = REC[k]
        # 补全 market（由赔率去水）
        if r.get("market") is None and r.get("oh"):
            r["market"] = devig(r["oh"], r["od"], r["oa"])
        # 结果标签
        if r.get("gh") is not None and r.get("ga") is not None:
            r["result"] = 0 if r["gh"] > r["ga"] else (1 if r["gh"] == r["ga"] else 2)
        for fld in ("market", "model", "fused"):
            if r.get(fld):
                r[fld] = [round(x, 4) for x in r[fld]]
        out.append(r)

    # 完备性分级
    def grade(r):
        has_o = r.get("oh") is not None
        has_m = r.get("model") is not None or r.get("model_home") is not None
        has_r = r.get("result") is not None
        return ("A" if (has_o and has_m and has_r) else
                "B" if (has_m and has_r) else
                "C" if (has_o and has_r) else "D")

    for r in out:
        r["grade"] = grade(r)

    # v5.9.16 / P2-6：写出前把内部键 model 改名为 model_legacy_v2_9 ——
    #   该列是旧版 v2.9.x 基本面链路的产物，与当前模型平均差 15.4pp，
    #   原名 "model" 会被误读成"当前模型基线"（消费脚本已做键名兼容映射）。
    for r in out:
        if "model" in r:
            r["model_legacy_v2_9"] = r.pop("model")

    with io.open(os.path.join(BASE, "triple_dataset.json"), "w", encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    cols = ["batch", "code", "grade", "league", "home", "away", "matchup",
            "oh", "od", "oa", "market", "model_legacy_v2_9", "fused", "gh", "ga", "result"]
    with io.open(os.path.join(BASE, "triple_dataset.csv"), "w", encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        for r in out:
            w.writerow({c: r.get(c, '') for c in cols})

    if CONFLICT:
        print("\n[!] 对位冲突 %d 处（已保留先到值，配对可能错位）:" % len(CONFLICT))
        for b, c, a1, a2 in CONFLICT[:20]:
            print("    %s %s: %r  vs  %r" % (b, c, a1, a2))
    else:
        print("\n[OK] 无对位冲突：同一编号在预测表与复盘表中指向同一场比赛")

    import collections
    g = collections.Counter(r["grade"] for r in out)
    b = collections.Counter(r["batch"] for r in out)
    print("总记录: %d" % len(out))
    print("分级: %s" % dict(g))
    print("按批次: %s" % dict(sorted(b.items())))
    print()
    print("%-6s %-5s %-3s %-8s %-26s %-18s %-22s %-22s %-6s" %
          ("批次", "编号", "级", "联赛", "对阵", "赔率", "市场", "模型", "赛果"))
    for r in out:
        if r["grade"] in ("A", "B", "C"):
            print("%-6s %-5s %-3s %-8s %-26s %-18s %-22s %-22s %-6s" % (
                r["batch"], r["code"], r["grade"], (r.get("league") or "")[:8],
                (r.get("matchup") or (str(r.get("home") or '') + " vs " + str(r.get("away") or '')))[:26],
                ("%.2f/%.2f/%.2f" % (r["oh"], r["od"], r["oa"])) if r.get("oh") else "-",
                ('/'.join("%.1f" % (x * 100) for x in r["market"])) if r.get("market") else "-",
                ('/'.join("%.1f" % (x * 100) for x in r["model"])) if r.get("model") else "-",
                ("%s-%s" % (r["gh"], r["ga"])) if r.get("gh") is not None else "-"))


if __name__ == "__main__":
    main()
