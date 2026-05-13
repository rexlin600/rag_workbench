"""
DocumentQAService._build_prompts 去重逻辑单元测试

覆盖场景：
- 近似重复 chunk（SequenceMatcher ratio >= 0.9）被移除，保留首次出现
- 完全不同的 chunk 全部保留
- 第一条出现的 chunk（迭代序中靠前）在重复时胜出
"""
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List
from unittest.mock import AsyncMock, MagicMock

import pytest

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.services.workflow.document_qa_service import DocumentQAService


@dataclass
class _FakeResult:
    """最小检索结果存根，不含 rerank_score（令代码走 result.score 分支）"""
    content: str
    score: float
    id: int


@dataclass
class _FakeSearchResults:
    results: List[_FakeResult]


def _make_service() -> DocumentQAService:
    return DocumentQAService(AsyncMock())


def _make_llm_config(max_input_tokens: int = 100_000):
    cfg = MagicMock()
    cfg.max_input_tokens = max_input_tokens
    cfg.context_window = None
    cfg.provider = "test_provider"
    cfg.model_name = "test_model"
    return cfg


# ---------------------------------------------------------------------------
# 测试辅助文本（英文，便于 SequenceMatcher 计算）
# ---------------------------------------------------------------------------

_TEXT_A = (
    "The quick brown fox jumps over the lazy dog. "
    "This is sample content for a RAG retrieval test."
)
_TEXT_A_NEAR_COPY = (  # 仅改最后一个词，ratio ≈ 0.97
    "The quick brown fox jumps over the lazy dog. "
    "This is sample content for a RAG retrieval demo."
)
_TEXT_B = (
    "Machine learning models require large training datasets "
    "to achieve good performance in real-world tasks."
)
_TEXT_C = (
    "Transformer architectures have revolutionized natural language processing "
    "since the publication of the Attention Is All You Need paper."
)


class TestBuildPromptsDedup:
    def _call(self, results: List[_FakeResult], question: str = "Test?") -> tuple:
        service = _make_service()
        search_results = _FakeSearchResults(results=results)
        return DocumentQAService._build_prompts(
            service,
            question=question,
            search_results=search_results,
            prompt_template=None,
            llm_config=_make_llm_config(),
            llm_parameters={"max_tokens": 1000},
            memory_context="",
            memory_tokens=0,
        )

    def test_near_duplicate_removed(self):
        """两条近似重复的 chunk 只保留第一条"""
        results = [
            _FakeResult(content=_TEXT_A, score=0.90, id=1),
            _FakeResult(content=_TEXT_A_NEAR_COPY, score=0.85, id=2),
            _FakeResult(content=_TEXT_B, score=0.80, id=3),
        ]
        _, user_prompt = self._call(results)
        # 去重后只有 2 条文档进入上下文
        assert "共 2 条" in user_prompt

    def test_identical_duplicate_removed(self):
        """完全相同内容只保留首条"""
        results = [
            _FakeResult(content=_TEXT_A, score=0.90, id=1),
            _FakeResult(content=_TEXT_A, score=0.85, id=2),  # 完全重复
        ]
        _, user_prompt = self._call(results)
        assert "共 1 条" in user_prompt

    def test_distinct_chunks_all_kept(self):
        """三条完全不同的 chunk 全部保留"""
        results = [
            _FakeResult(content=_TEXT_A, score=0.90, id=1),
            _FakeResult(content=_TEXT_B, score=0.85, id=2),
            _FakeResult(content=_TEXT_C, score=0.80, id=3),
        ]
        _, user_prompt = self._call(results)
        assert "共 3 条" in user_prompt

    def test_first_occurrence_wins(self):
        """先出现的 chunk 胜出（即使后者分数更高也应被去重掉）"""
        # id=1 先出现，id=2 近似重复且 score 更高
        results = [
            _FakeResult(content=_TEXT_A, score=0.75, id=1),        # 先出现，保留
            _FakeResult(content=_TEXT_A_NEAR_COPY, score=0.95, id=2),  # 去重
        ]
        _, user_prompt = self._call(results)
        # 只有 1 条
        assert "共 1 条" in user_prompt
        # 保留的是 id=1 对应的 idx=1
        assert "[doc:1]" in user_prompt

    def test_single_chunk_no_dedup(self):
        """单条文档不触发去重逻辑"""
        results = [
            _FakeResult(content=_TEXT_A, score=0.90, id=1),
        ]
        _, user_prompt = self._call(results)
        assert "共 1 条" in user_prompt

    def test_empty_results(self):
        """空检索结果正常返回，不崩溃"""
        _, user_prompt = self._call([])
        assert "共 0 条" in user_prompt

    def test_dedup_preserves_content_in_prompt(self):
        """去重保留的文档内容出现在最终 prompt 中"""
        results = [
            _FakeResult(content=_TEXT_A, score=0.90, id=1),
            _FakeResult(content=_TEXT_A, score=0.85, id=2),
            _FakeResult(content=_TEXT_B, score=0.80, id=3),
        ]
        _, user_prompt = self._call(results)
        assert _TEXT_A in user_prompt
        assert _TEXT_B in user_prompt

    def test_multiple_duplicate_groups(self):
        """多个独立重复组，每组只保留首条"""
        results = [
            _FakeResult(content=_TEXT_A, score=0.95, id=1),       # 组 1 首条
            _FakeResult(content=_TEXT_A, score=0.90, id=2),       # 组 1 重复
            _FakeResult(content=_TEXT_B, score=0.85, id=3),       # 组 2 首条
            _FakeResult(content=_TEXT_B, score=0.80, id=4),       # 组 2 重复
            _FakeResult(content=_TEXT_C, score=0.75, id=5),       # 独立
        ]
        _, user_prompt = self._call(results)
        assert "共 3 条" in user_prompt


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
