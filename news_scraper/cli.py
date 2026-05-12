"""
命令行入口，方便定时任务跑批。

示例:
    python cli.py --years 3 --out output/result.csv
    python cli.py --start 2023-05-01 --end 2026-05-12 \
        --keywords "团委书记,支部书记,团支书" \
        --enterprise "企业,公司,集团,国企,央企" \
        --format md --out output/result.md
"""
import argparse
import csv
import json
import logging
import sys
from datetime import date, timedelta
from pathlib import Path

from scraper import run_search, SearchConfig


def _split(s):
    return [x.strip() for x in (s or "").replace("，", ",").replace("、", ",").split(",") if x.strip()]


def _progress(stage, cur, total, msg):
    sys.stderr.write(f"\r[{stage}] {cur}/{total} {msg[:60]}".ljust(100))
    sys.stderr.flush()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--keywords", default="团委书记,支部书记,团支书")
    p.add_argument("--enterprise", default="企业,公司,集团,国企,央企,民企,厂,车间,项目部")
    p.add_argument("--years", type=int, default=3, help="近 N 年，与 --start/--end 二选一")
    p.add_argument("--start", help="YYYY-MM-DD")
    p.add_argument("--end", help="YYYY-MM-DD")
    p.add_argument("--engines", default="youth_search,baidu,bing")
    p.add_argument("--max-pages", type=int, default=5)
    p.add_argument("--require-enterprise", action="store_true")
    p.add_argument("--format", choices=["csv", "json", "md"], default="csv")
    p.add_argument("--out", default="output/result.csv")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s | %(message)s")

    today = date.today()
    start = date.fromisoformat(args.start) if args.start else today - timedelta(days=365 * args.years)
    end = date.fromisoformat(args.end) if args.end else today

    cfg = SearchConfig(
        keywords=_split(args.keywords),
        enterprise_keywords=_split(args.enterprise),
        start_date=start, end_date=end,
        max_pages_per_engine=args.max_pages,
        engines=tuple(_split(args.engines)),
        require_enterprise=args.require_enterprise,
    )

    articles = run_search(cfg, progress=_progress)
    sys.stderr.write("\n")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    rows = [a.to_dict() for a in articles]
    if args.format == "json":
        out_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    elif args.format == "csv":
        with out_path.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["title", "source", "publish_date", "score",
                        "keywords_hit", "enterprise_hit", "engine", "url", "snippet"])
            for a in rows:
                w.writerow([a["title"], a["source"], a["publish_date"], a["score"],
                            "/".join(a["keywords_hit"]),
                            "/".join(a["enterprise_hit"]),
                            a["engine"], a["url"], a["snippet"]])
    else:
        lines = ["| # | 标题 | 来源 | 日期 | 分 | 命中 | 链接 |",
                 "|---|------|------|------|----|------|------|"]
        for i, a in enumerate(rows, 1):
            title = (a["title"] or "").replace("|", "/")
            tags = "/".join(a["keywords_hit"] + a["enterprise_hit"])
            lines.append(f"| {i} | {title} | {a['source']} | "
                         f"{a['publish_date']} | {a['score']} | {tags} | [link]({a['url']}) |")
        out_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"已写入 {len(rows)} 条 → {out_path}")


if __name__ == "__main__":
    main()
