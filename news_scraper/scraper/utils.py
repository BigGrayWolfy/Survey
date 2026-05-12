import re
from datetime import date, datetime
from typing import Optional
from urllib.parse import urlparse

CYOL_DOMAINS = ("cyol.com", "youth.cn")
DATE_PATTERNS = [
    re.compile(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})"),
    re.compile(r"(20\d{2})(\d{2})(\d{2})"),
]


def parse_date(text: str) -> Optional[date]:
    if not text:
        return None
    for pat in DATE_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                return date(y, mo, d)
            except ValueError:
                continue
    return None


def classify_source(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if "zqb.cyol.com" in host or "paper.cyol.com" in host:
        return "中国青年报"
    if "cyol.com" in host:
        return "中国青年网/中青在线"
    if "youth.cn" in host:
        return "中国青年网"
    return "其他"


def is_cyol_url(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    return any(host.endswith(d) or ("." + d) in ("." + host) for d in CYOL_DOMAINS)


def clean_text(s: str) -> str:
    if not s:
        return ""
    return re.sub(r"\s+", " ", s).strip()


def hits(text: str, keywords) -> list:
    if not text:
        return []
    return [k for k in keywords if k in text]


def score_article(title: str, snippet: str, kw_hits, ent_hits) -> float:
    base = 0.0
    blob = (title or "") + " " + (snippet or "")
    base += 2.0 * len(set(kw_hits))
    base += 1.5 * len(set(ent_hits))
    # 标题命中加权
    base += sum(1.5 for k in kw_hits if k in (title or ""))
    base += sum(1.0 for k in ent_hits if k in (title or ""))
    # 事迹类词加分
    for w in ("事迹", "先进", "标兵", "榜样", "风采", "故事", "专访", "人物"):
        if w in blob:
            base += 0.6
    return round(base, 2)
