from typing import List, Optional
from pydantic import BaseModel


class RerankInvokeRequest(BaseModel):
    provider: str
    model_name: str
    query: str
    documents: List[str]
    top_n: Optional[int] = None
