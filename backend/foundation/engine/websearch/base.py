"""
WebSearch 策略基类
定义所有 WebSearch 策略的通用接口
"""
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class WebSearchResult:
    url: str
    title: str
    content: str
    score: float = 1.0
    published_date: str | None = None
    source_name: str | None = None


class AbstractWebSearchStrategy(ABC):
    """WebSearch 策略基类"""

    def __init__(self, provider: str, config: Any):
        self.provider = provider
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)

    @abstractmethod
    async def search(self, query: str, max_results: int = 5) -> list[WebSearchResult]:
        """执行搜索，返回结果列表"""
        ...
