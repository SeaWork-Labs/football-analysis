#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fetch_understat_xg.py — 从 Understat 抓取逐场 xG 数据集（浏览器驱动，可复现）

背景：Understat 联赛页把整季逐场数据内嵌在 window.datesData（JS 渲染），
直接 HTTP 抓取会被拦截；本脚本通过 xbrowser（xb CLI）驱动真实浏览器读取
window.datesData 并落盘为 CSV，无需任何 API key。

依赖：已安装 xbrowser 技能（xb CLI）。环境变量：
  QCLAW_CLI_NODE_BINARY        QClaw 自带 node（绝对路径）
  AGENT_BROWSER_EXECUTABLE_PATH 本机 Chrome/Edge 可执行文件绝对路径
    （本机实测：不设置该变量时 agent-browser 拉起浏览器会“启动后立即退出”）

用法：
  python fetch_understat_xg.py EPL 2018 2024
  → 输出 understat/EPL_xg_all.csv（列：date,home,away,hg,ag,xgh,xga）

赛季参数为「起始年」：2024 = 2024/25 赛季。
"""
import json
import os
import subprocess
import sys
import time

NODE = os.environ.get("QCLAW_CLI_NODE_BINARY", "node")
XB = os.environ.get(
    "XB_CLI",
    os.path.join(os.path.expanduser("~"), ".qclaw", "skills", "xbrowser", "scripts", "xb.cjs"),
)
BROWSER = os.environ.get("XB_BROWSER", "chrome")

EXTRACT_JS = (
    "(function(){var a=(window.datesData||[]).filter(function(d){return d.isResult})"
    ".map(function(d){return [d.datetime.slice(0,10),d.h.title,d.a.title,d.goals.h,"
    "d.goals.a,Math.round(d.xG.h*10000)/10000,Math.round(d.xG.a*10000)/10000].join('|')});"
    "return a.join('\\n')})()"
)


def _xb(args, timeout=90):
    cmd = [NODE, XB, "run", "--browser", BROWSER, "--timeout", "29000", "--"] + list(args)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    try:
        return json.loads(p.stdout)
    except Exception:
        return {"error": p.stdout[:500], "stderr": p.stderr[:500]}


def eval_js(js, timeout=90):
    j = _xb(["eval", js], timeout=timeout)
    try:
        return j["data"]["result"]["data"]["result"]
    except Exception:
        return None


def fetch_league_season(league, year):
    url = f"https://understat.com/league/{league}/{year}"
    _xb(["open", url], timeout=60)   # open 常报 30s 超时，但页面通常已加载完成
    time.sleep(1.5)
    txt = eval_js(EXTRACT_JS)
    if not isinstance(txt, str):
        return []
    return [ln for ln in txt.split("\n") if ln.strip()]


def main():
    league = sys.argv[1] if len(sys.argv) > 1 else "EPL"
    y0 = int(sys.argv[2]) if len(sys.argv) > 2 else 2018
    y1 = int(sys.argv[3]) if len(sys.argv) > 3 else 2024
    outdir = os.path.join(os.path.dirname(os.path.abspath(__file__)))
    os.makedirs(outdir, exist_ok=True)
    rows = []
    for y in range(y0, y1 + 1):
        got = fetch_league_season(league, y)
        print(f"[{league} {y}] rows={len(got)}", flush=True)
        rows.extend(got)
    out = os.path.join(outdir, f"{league}_xg_all.csv")
    with open(out, "w", encoding="utf-8", newline="") as fh:
        fh.write("date,home,away,hg,ag,xgh,xga\n")
        for ln in rows:
            fh.write(",".join(ln.split("|")) + "\n")
    print(f"DONE total={len(rows)} -> {out}")


if __name__ == "__main__":
    main()
