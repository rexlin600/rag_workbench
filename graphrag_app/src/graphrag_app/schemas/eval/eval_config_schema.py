from typing import Optional
from pydantic import BaseModel, Field


class EvalConfigResp(BaseModel):
    id: int
    llm_config_id: int
    embedding_config_id: Optional[int] = None
    embedding_dimension: int

    class Config:
        from_attributes = True


class EvalConfigUpsertReq(BaseModel):
    llm_config_id: int = Field(description="RAGAS judge LLM 配置 ID")
    embedding_config_id: Optional[int] = Field(
        default=None, description="AnswerRelevancy Embedding 配置 ID"
    )
    embedding_dimension: int = Field(default=1024, ge=64, le=8192)
