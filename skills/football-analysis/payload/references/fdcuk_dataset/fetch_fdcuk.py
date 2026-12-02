#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fetch_fdcuk.py — 下载 football-data.co.uk 多赛季逐场数据（时变衰减 Dixon-Coles 用）。

来源：https://www.football-data.co.uk/mmz4281/<season>/<league>.csv
  season 形如 1819/1920/.../2425；league 形如 E0/E1/SP1/D1/I1/F1/N1/P1。
  字段含 Date/HomeTeam/AwayTeam/FTHG/FTAG/FTR（比分与赛果），另有 HST/AST 等射门数据。

用法：
  python fetch_fdcuk.py --league E0 --seasons 1819 1920 2021 2122 2223 2324 2425 --out ./E0
  python fetch_fdcuk.py --league SP1 --seasons 2122 2223 2324 2425 --out ./SP1
下载后：
  python ../../football_calc.py --fit-dc-file ./E0 --dc-half-life 180
"""
import argparse
import os
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) football-analysis/5.9.11"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", default="E0", help="联赛代码，如 E0(英超)/SP1(西甲)/D1(德甲)")
    ap.add_argument("--seasons", nargs="+", default=["1819", "1920", "2021", "2122", "2223", "2324", "2425"])
    ap.add_argument("--out", default=".", help="输出目录")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    for s in args.seasons:
        url = f"https://www.football-data.co.uk/mmz4281/{s}/{args.league}.csv"
        dst = os.path.join(args.out, f"{args.league}_{s}.csv")
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            with open(dst, "wb") as fh:
                fh.write(data)
            print(f"OK  {os.path.basename(dst)}  {len(data)} bytes")
        except Exception as e:  # noqa: BLE001
            print(f"ERR {s}: {e}")


if __name__ == "__main__":
    main()
