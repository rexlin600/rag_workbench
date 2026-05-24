from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ParsedDocument:
    page_content: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ChunkResult:
    chunks: List[ParsedDocument]
    strategy: str
    total_chars: int


@dataclass
class EmbeddingResult:
    vectors: List[List[float]]
    model_name: str
    total_tokens: int


@dataclass
class SearchHit:
    doc_id: str
    text: str
    score: float
    metadata: Dict[str, Any] = field(default_factory=dict)
    rerank_score: Optional[float] = None
