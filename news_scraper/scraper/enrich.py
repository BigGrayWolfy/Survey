"""
拿到搜索结果摘要后，按需访问详情页补全发布日期、正文片段。
访问失败时回退到摘要里抽到的日期，不让整条流水线挂掉。
"""
import re
import logging
from typing import Optional
from datetime import date

import requests
from bs4 import BeautifulSoup

from .utils import parse_date, clean_text, is_cyol_url
from .engines import HEADERS

log = logging.getLogger("scraper.enrich")

DATE_META_KEYS = ("PubDate", "pubdate", "publishdate", "article:published_time",
                  "og:published_time", "DC.date.issued")


def fetch_article_meta(url: str, timeout: int = 15) -> dict:
    """
    返回 {"publish_date": date|None, "body": str}
    """
    out = {"publish_date": None, "body": ""}
    if not is_cyol_url(url):
        return out
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
        r.encoding = r.apparent_encoding or "utf-8"
        html = r.text
    except requests.RequestException as e:
        log.debug("enrich fetch fail: %s", e)
        return out

    soup = BeautifulSoup(html, "html.parser")

    # meta 标签
    for m in soup.find_all("meta"):
        name = (m.get("name") or m.get("property") or "").lower()
        if any(k.lower() in name for k in DATE_META_KEYS):
            d = parse_date(m.get("content") or "")
            if d:
                out["publish_date"] = d
                break

    # URL 中的日期路径 (中青报/中青网常见 /2024/0915/ 或 /20240915/)
    if not out["publish_date"]:
        m = re.search(r"/(20\d{2})[-/]?(\d{2})[-/]?(\d{2})/", url)
        if m:
            try:
                out["publish_date"] = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                pass

    # 页面文本里再找一次
    if not out["publish_date"]:
        text_chunk = clean_text(soup.get_text(" "))[:2000]
        out["publish_date"] = parse_date(text_chunk)

    # 正文片段
    body_el = (soup.find(class_=re.compile("article|content|TRS_Editor|main-text"))
               or soup.find("article"))
    if body_el:
        out["body"] = clean_text(body_el.get_text(" "))[:600]
    return out
