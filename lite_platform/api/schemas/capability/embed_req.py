from typing import List, Optional
from pydantic import BaseModel


class EmbedRequest(BaseModel):
    provider: str
    model_name: str
    texts: List[str]
    dimension: Optional[int] = None
