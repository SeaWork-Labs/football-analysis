# xG 数据集（Understat 逐场 xG）

v5.9.13 起，模型接入**真实 xG 数据**（此前 xG 维度仅有框架、无稳定数据源）。

## 数据来源

[Understat](https://understat.com/) 联赛页把整季逐场数据内嵌在 `window.datesData`
（JS 渲染，直接 HTTP 抓取会被拦截）。本目录的抓取器用 **xbrowser（xb CLI）驱动真实
浏览器**读取该对象并落盘，无需 API key、无需付费源。

## 文件

| 文件 | 说明 |
|------|------|
| `EPL_xg_all.csv` | 英超 2018/19 → 2024/25 共 **2660 场**逐场 goals + xG |
| `fetch_understat_xg.py` | 可复现抓取器（支持任意联赛/赛季区间） |

### CSV 列定义

```
date,home,away,hg,ag,xgh,xga
2018-08-10,Manchester United,Leicester,2,1,1.5137,1.7381
```

- `date`：比赛日期（YYYY-MM-DD）
- `home` / `away`：主/客队（Understat 全名）
- `hg` / `ag`：全场进球（主/客）
- `xgh` / `xga`：主队 / 客队在该场创造的 xG

> 注意：`xgh` 是**主队**创造的 xG，`xga` 是**客队**创造的 xG（非「进球-失球」语义）。

## 复现抓取

```bash
# 前置：已安装 xbrowser 技能；设置本机浏览器路径
set AGENT_BROWSER_EXECUTABLE_PATH=C:\Program Files\Google\Chrome\Application\chrome.exe
set QCLAW_CLI_NODE_BINARY=C:\Program Files\QClaw\v0.3.0.631\resources\node\node.exe

python fetch_understat_xg.py EPL 2018 2024
```

赛季参数为**起始年**：`2024` = 2024/25 赛季。

## 模型接入（v5.9.13）

```python
ms = load_understat_xg("references/xg_dataset/EPL_xg_all.csv")
fx = fixture_xg(ms, "Arsenal", "Chelsea")          # 场地感知滚动 xG
analyze_match("英超", 2.10, 3.50, 3.30, xg_home=fx["xg_home"], xg_away=fx["xg_away"])
```

CLI：

```bash
python football_calc.py --xg-form   references/xg_dataset/EPL_xg_all.csv Arsenal
python football_calc.py --xg-analyze references/xg_dataset/EPL_xg_all.csv Arsenal Chelsea
```

## 已知限界

- 队名跨源不一致（Understat 全名 vs football-data.co.uk 缩写）：已内置
  `UNDERSTAT_TEAM_ALIAS` 归一化，未覆盖队名需自行补充。
- 抓取依赖浏览器；`open` 常报 30s 超时属正常（页面已加载），随后的 `eval` 可正常取值。
- 仅含 xG 与赛果，**不含**射门/伤停/阵容等更细粒度字段。
