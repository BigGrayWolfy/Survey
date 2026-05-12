# 中青报 / 中青网 团委·支部书记 报道检索工具

自动从 **中国青年报**（zqb.cyol.com / paper.cyol.com）、**中国青年网 / 中青在线**（youth.cn / cyol.com）检索近 N 年带有"团委书记 / 支部书记 / 团支书"关键词的活动与人物报道，重点筛选 **企业** 团委/支部书记事迹。

工具同时提供：

- 一个轻量 **Flask 网页 UI**（输入关键词、企业词、日期范围，实时进度、表格查看、CSV/JSON/Markdown 导出）
- 一个 **命令行入口** `cli.py`，便于定时任务跑批

## 检索策略（三源融合）

1. **so.youth.cn 站内搜索** — 最权威，命中 youth.cn / cyol.com 域
2. **百度 site: 限定** — `site:cyol.com OR site:youth.cn`
3. **Bing site: 限定** — 海外稳，作为补充召回

三源结果按 URL 去重，详情页二次抓取补全 **发布日期**（meta 标签 / URL 路径 / 正文）。

## 过滤 + 打分

- 主关键词：默认 `团委书记 / 支部书记 / 团支书`，命中其一即纳入候选
- 企业相关词：默认 `企业 / 公司 / 集团 / 国企 / 央企 / 民企 / 厂 / 车间 / 项目部 / 分公司 / 子公司 / 事业部`，命中则提分
- 日期：默认近 3 年（今天倒推 1095 天），按发布日期过滤
- 事迹类词（事迹 / 先进 / 标兵 / 榜样 / 风采 / 故事 / 专访 / 人物）额外加分
- 标题命中权重高于摘要命中

按综合分降序排列，结果可直接用于人工二次筛选。

## 安装

```bash
cd news_scraper
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## 用法一：网页界面

```bash
python app.py            # 默认 http://127.0.0.1:5000
python app.py --port 8000 --host 0.0.0.0
```

界面操作：

1. 调整关键词 / 企业词（中文逗号、英文逗号、顿号均可分隔）
2. 选定日期范围（默认近 3 年）
3. 勾选引擎（推荐三个全开），可选 "仅保留企业相关"
4. 点击 **开始检索**，下方实时显示进度
5. 结果以表格呈现，按需点 **导出 CSV / JSON / Markdown**

## 用法二：命令行

```bash
# 近 3 年，默认关键词，CSV 输出
python cli.py --years 3 --out output/result.csv

# 自定义日期 + Markdown 输出 + 仅企业
python cli.py \
  --start 2023-05-01 --end 2026-05-12 \
  --keywords "团委书记,支部书记,团支书" \
  --enterprise "企业,公司,集团,国企,央企,事业部" \
  --require-enterprise \
  --format md --out output/qiye-shuji.md \
  -v
```

输出字段：`title, source, publish_date, score, keywords_hit, enterprise_hit, engine, url, snippet`。

## 工程结构

```
news_scraper/
├── app.py                  # Flask Web UI 入口
├── cli.py                  # 命令行入口
├── requirements.txt
├── templates/index.html    # 网页前端
├── scraper/
│   ├── engines.py          # 三个搜索引擎适配器
│   ├── enrich.py           # 详情页日期 / 正文补全
│   ├── models.py           # SearchConfig / Article 数据类
│   ├── pipeline.py         # 主流水线
│   └── utils.py            # 日期解析、来源识别、打分
└── output/                 # 结果输出目录
```

## 注意事项

- 百度 / Bing 抓取在大量翻页时可能触发风控。脚本内置请求间隔（默认 1.2 秒），如遇 403/302 可适度调大 `request_delay`。
- 中青网详情页历史结构多次变更，发布日期解析采用 **meta → URL → 正文** 三级回退，仍可能缺失。Web UI 中保留无日期项但分数减半，便于人工复核。
- 该工具仅做公开网页检索与摘要展示，不下载或转载原文，请在合规前提下使用。
