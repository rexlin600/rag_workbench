from typing import List
from pydantic import BaseModel


class RerankInvokeResult(BaseModel):
    index: int
    score: float
    document: str


class RerankInvokeResponse(BaseModel):
    results: List[RerankInvokeResult]
    total: int
    rerank_tokens: int
    execution_time_ms: float
