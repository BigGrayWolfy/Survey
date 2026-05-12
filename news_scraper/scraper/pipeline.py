"""
检索 → 去重 → 详情页补全 → 关键词/日期过滤 → 打分 → 排序
"""
import logging
from datetime import date
from typing import List, Iterable

from .models import Article, SearchConfig
from .engines import ENGINE_FUNCS
from .enrich import fetch_article_meta
from .utils import classify_source, hits, score_article, parse_date

log = logging.getLogger("scraper.pipeline")


def _build_queries(cfg: SearchConfig) -> List[str]:
    # 用主关键词构造多轮查询。企业词作为可选 booster。
    queries = list(cfg.keywords)
    if cfg.enterprise_keywords:
        # 与企业词配对，提高企业相关召回
        for k in cfg.keywords:
            for e in cfg.enterprise_keywords[:3]:
                queries.append(f"{k} {e}")
    # 去重保序
    seen, out = set(), []
    for q in queries:
        if q not in seen:
            seen.add(q)
            out.append(q)
    return out


def run_search(cfg: SearchConfig, progress=None, enrich: bool = True) -> List[Article]:
    """
    progress: 可选回调 fn(stage:str, current:int, total:int, msg:str)
    """
    def report(stage, cur, total, msg=""):
        if progress:
            try:
                progress(stage, cur, total, msg)
            except Exception:
                pass

    raw = []
    queries = _build_queries(cfg)
    total_calls = len(queries) * len(cfg.engines)
    done = 0
    for q in queries:
        for engine in cfg.engines:
            fn = ENGINE_FUNCS.get(engine)
            if not fn:
                done += 1
                continue
            try:
                hits_raw = fn(q, max_pages=cfg.max_pages_per_engine,
                              timeout=cfg.request_timeout,
                              delay=cfg.request_delay)
            except Exception as e:
                log.warning("engine %s query=%r failed: %s", engine, q, e)
                hits_raw = []
            for h in hits_raw:
                raw.append(h)
            done += 1
            report("search", done, total_calls, f"{engine} «{q}» → {len(hits_raw)}")

    # 全局 URL 去重
    seen, dedup = set(), []
    for r in raw:
        u = (r.get("url") or "").split("#")[0]
        if not u or u in seen:
            continue
        seen.add(u)
        dedup.append(r)
    report("dedupe", len(dedup), len(raw), f"去重 {len(raw)} → {len(dedup)}")

    # 详情页补全
    articles: List[Article] = []
    for i, r in enumerate(dedup, 1):
        pdate = parse_date(r.get("publish_date") or "")
        body = ""
        if enrich and (pdate is None):
            meta = fetch_article_meta(r["url"], timeout=cfg.request_timeout)
            pdate = pdate or meta.get("publish_date")
            body = meta.get("body", "")
        blob = " ".join([r.get("title") or "", r.get("snippet") or "", body])
        kw_hits = hits(blob, cfg.keywords)
        ent_hits = hits(blob, cfg.enterprise_keywords)

        articles.append(Article(
            title=r.get("title") or "",
            url=r["url"],
            source=classify_source(r["url"]),
            publish_date=pdate,
            snippet=(r.get("snippet") or body)[:300],
            engine=r.get("engine") or "",
            keywords_hit=kw_hits,
            enterprise_hit=ent_hits,
            score=score_article(r.get("title") or "", blob, kw_hits, ent_hits),
        ))
        if i % 10 == 0:
            report("enrich", i, len(dedup), f"已补全 {i}/{len(dedup)}")
    report("enrich", len(dedup), len(dedup), "详情补全完成")

    # 过滤
    filtered = []
    for a in articles:
        if not a.keywords_hit:
            continue
        if cfg.require_enterprise and not a.enterprise_hit:
            continue
        if a.publish_date:
            if a.publish_date < cfg.start_date or a.publish_date > cfg.end_date:
                continue
        # 没有日期的条目保留，但分数减半（用户可在 UI 中筛除）
        else:
            a.score = round(a.score * 0.5, 2)
        filtered.append(a)

    filtered.sort(key=lambda x: (x.score, x.publish_date or date(1970, 1, 1)),
                  reverse=True)
    report("done", len(filtered), len(articles), f"最终 {len(filtered)} 条")
    return filtered
