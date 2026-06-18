from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class EvalConfigResp(BaseModel):
    id: int
    llm_config_id: int
    embedding_config_id: Optional[int] = None
    embedding_dimension: int
    collection_config: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True


class EvalConfigUpsertReq(BaseModel):
    llm_config_id: int = Field(description="RAGAS judge LLM 配置 ID")
    embedding_config_id: Optional[int] = Field(
        default=None, description="AnswerRelevancy Embedding 配置 ID"
    )
    embedding_dimension: int = Field(default=1024, ge=64, le=8192)
    collection_config: Optional[Dict[str, Any]] = Field(
        default=None,
        description=(
            "评测时 QA 调用所需的知识库连接参数，"
            "需包含 provider / vector_db_name / collection_name / "
            "embedding_provider / embedding_model 等字段"
        ),
    )
