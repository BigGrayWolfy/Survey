"""
三个站内搜索引擎适配器。统一接口：
    search(query, max_pages, timeout) -> list[dict]
返回的每条记录包含: title / url / snippet / publish_date(str|None) / engine
HTML 解析尽量宽松，遇到站点改版时记录告警但不抛出。
"""
import re
import time
import logging
from urllib.parse import quote, urljoin
from typing import List, Dict

import requests
from bs4 import BeautifulSoup

from .utils import parse_date, clean_text

log = logging.getLogger("scraper.engines")

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
HEADERS = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}


def _get(url, timeout=15, **kw):
    return requests.get(url, headers=HEADERS, timeout=timeout, **kw)


# ---------- 1. 中国青年网站内搜索 (so.youth.cn) ----------
def search_youth(query: str, max_pages: int = 5, timeout: int = 15,
                 delay: float = 1.2) -> List[Dict]:
    """
    so.youth.cn 走的是 google CSE / 站内自建索引。这里用其公开 ajax 接口。
    若接口变化，回退到普通 HTML 解析。
    """
    results = []
    base = "http://so.youth.cn/cse/search"
    for page in range(1, max_pages + 1):
        params = {"q": query, "p": page - 1, "s": "5552582490117026748"}
        try:
            r = _get(base, timeout=timeout, params=params)
            r.encoding = r.apparent_encoding or "utf-8"
        except requests.RequestException as e:
            log.warning("youth fetch fail p=%s: %s", page, e)
            break
        soup = BeautifulSoup(r.text, "html.parser")
        cards = soup.select("div.result, div.f, div.resultItem")
        if not cards:
            # 尝试通用 a 链接抽取
            cards = soup.select("a")
        found = 0
        for c in cards:
            a = c.find("a") if c.name != "a" else c
            if not a or not a.get("href"):
                continue
            href = a["href"]
            if "youth.cn" not in href and "cyol.com" not in href:
                continue
            title = clean_text(a.get_text())
            if not title or len(title) < 4:
                continue
            snippet_el = c.find(class_=re.compile("c-abstract|snippet|abstract|desc"))
            snippet = clean_text(snippet_el.get_text()) if snippet_el else ""
            dt_el = c.find(class_=re.compile("c-color-gray|date|time"))
            d = parse_date(dt_el.get_text() if dt_el else snippet)
            results.append({
                "title": title, "url": href, "snippet": snippet,
                "publish_date": d.isoformat() if d else None,
                "engine": "youth_search",
            })
            found += 1
        if found == 0:
            break
        time.sleep(delay)
    return _dedupe(results)


# ---------- 2. Baidu site:cyol.com|youth.cn ----------
def search_baidu(query: str, max_pages: int = 5, timeout: int = 15,
                 delay: float = 1.2) -> List[Dict]:
    results = []
    q = f"({query}) (site:cyol.com OR site:youth.cn)"
    for page in range(max_pages):
        params = {"wd": q, "pn": page * 10, "rn": 10}
        try:
            r = _get("https://www.baidu.com/s", timeout=timeout, params=params)
            r.encoding = "utf-8"
        except requests.RequestException as e:
            log.warning("baidu fetch fail p=%s: %s", page, e)
            break
        soup = BeautifulSoup(r.text, "html.parser")
        cards = soup.select("div.result, div.c-container")
        if not cards:
            break
        for c in cards:
            a = c.find("a")
            if not a or not a.get("href"):
                continue
            title = clean_text(a.get_text())
            href = a["href"]
            snippet_el = c.find(class_=re.compile("c-abstract|content-right"))
            snippet = clean_text(snippet_el.get_text()) if snippet_el else ""
            # 百度抓取页面里通常带"X天前"或日期
            time_el = c.find(class_=re.compile("c-color-gray2|c-color-gray|c-showurl"))
            d = parse_date((time_el.get_text() if time_el else "") + " " + snippet)
            results.append({
                "title": title, "url": href, "snippet": snippet,
                "publish_date": d.isoformat() if d else None,
                "engine": "baidu",
            })
        time.sleep(delay)
    return _dedupe(results)


# ---------- 3. Bing site:cyol.com|youth.cn ----------
def search_bing(query: str, max_pages: int = 5, timeout: int = 15,
                delay: float = 1.2) -> List[Dict]:
    results = []
    q = f"({query}) (site:cyol.com OR site:youth.cn)"
    for page in range(max_pages):
        params = {"q": q, "first": page * 10 + 1, "FORM": "PERE"}
        try:
            r = _get("https://cn.bing.com/search", timeout=timeout, params=params)
            r.encoding = "utf-8"
        except requests.RequestException as e:
            log.warning("bing fetch fail p=%s: %s", page, e)
            break
        soup = BeautifulSoup(r.text, "html.parser")
        cards = soup.select("li.b_algo")
        if not cards:
            break
        for c in cards:
            h2 = c.find("h2")
            if not h2:
                continue
            a = h2.find("a")
            if not a or not a.get("href"):
                continue
            title = clean_text(a.get_text())
            href = a["href"]
            snippet_el = c.find("p") or c.find(class_=re.compile("b_caption|b_lineclamp"))
            snippet = clean_text(snippet_el.get_text()) if snippet_el else ""
            d = parse_date(snippet)
            results.append({
                "title": title, "url": href, "snippet": snippet,
                "publish_date": d.isoformat() if d else None,
                "engine": "bing",
            })
        time.sleep(delay)
    return _dedupe(results)


def _dedupe(items):
    seen, out = set(), []
    for x in items:
        u = (x.get("url") or "").split("#")[0]
        if not u or u in seen:
            continue
        seen.add(u)
        out.append(x)
    return out


ENGINE_FUNCS = {
    "youth_search": search_youth,
    "baidu": search_baidu,
    "bing": search_bing,
}
