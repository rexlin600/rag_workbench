from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class LLMInvokeRequest(BaseModel):
    llm_config_id: int
    messages: List[Dict[str, str]]
    runtime_params: Optional[Dict[str, Any]] = None
