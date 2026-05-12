from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from typing import Optional


@dataclass
class Article:
    title: str
    url: str
    source: str               # "中国青年报" / "中国青年网" / "其他"
    publish_date: Optional[date]
    snippet: str = ""
    engine: str = ""          # "youth_search" / "baidu" / "bing"
    keywords_hit: list = field(default_factory=list)
    enterprise_hit: list = field(default_factory=list)
    score: float = 0.0

    def to_dict(self):
        d = asdict(self)
        d["publish_date"] = self.publish_date.isoformat() if self.publish_date else ""
        return d


@dataclass
class SearchConfig:
    keywords: list             # 主关键词组，命中其一即纳入候选
    enterprise_keywords: list  # 企业相关加分词
    start_date: date
    end_date: date
    max_pages_per_engine: int = 5
    engines: tuple = ("youth_search", "baidu", "bing")
    require_enterprise: bool = False   # 是否强制要求命中企业词
    request_timeout: int = 15
    request_delay: float = 1.2         # 翻页间隔，避免触发风控
